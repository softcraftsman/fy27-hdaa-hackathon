"""Self-contained HDAA Gold bootstrap module; standard library only at import time."""

from datetime import date, timedelta
import hashlib
import json
import math
import re
import uuid
from pathlib import Path

CONTRACT_VERSION = "hdaa-gold-v1"
AS_OF = "2026-10-01"
SOURCE_COLUMNS = {
    "person": {"person_id", "year_of_birth", "month_of_birth", "day_of_birth",
               "birth_datetime", "gender_concept_id"},
    "condition_occurrence": {"condition_occurrence_id", "person_id",
                             "condition_concept_id", "condition_start_date"},
    "measurement": {"measurement_id", "person_id", "measurement_concept_id",
                    "measurement_date", "measurement_datetime", "value_as_number",
                    "unit_concept_id", "measurement_source_value"},
    "visit_occurrence": {"visit_occurrence_id", "person_id", "visit_concept_id",
                         "visit_start_date", "visit_end_date"},
    "observation_period": {"observation_period_id", "person_id",
                           "observation_period_start_date", "observation_period_end_date"},
    "death": {"person_id", "death_date"},
    "concept": {"concept_id", "concept_code", "vocabulary_id", "domain_id",
                "standard_concept", "invalid_reason", "valid_start_date", "valid_end_date"},
    "concept_relationship": {"concept_id_1", "concept_id_2", "relationship_id",
                             "invalid_reason", "valid_start_date", "valid_end_date"},
    "concept_ancestor": {"ancestor_concept_id", "descendant_concept_id"},
}
OUTPUTS = ("dim_patient", "dim_date", "fact_diabetes", "fact_encounter",
           "fact_inpatient_episode")


def namespace(parts):
    """Quote three explicit namespace components; never interpolate SQL fragments."""
    if len(parts) != 3 or any(not isinstance(p, str) or not p or "`" in p
                              or any(ord(c) < 32 for c in p) for p in parts):
        raise ValueError("Use (workspace name, lakehouse name, schema name).")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", parts[2]):
        raise ValueError("Schema must be a lowercase SQL identifier.")
    return ".".join(f"`{p}`" for p in parts)


def validate_manifest(manifest, source_schema):
    if (manifest.get("status") != "PASS"
            or manifest.get("data_kind") != "SYNTHETIC_TRAINING"
            or manifest.get("clinical_readiness") !=
            "CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED"):
        raise ValueError("A reconciled synthetic OMOP publication manifest is required.")
    fingerprint = manifest.get("input_fingerprint", "")
    if (not re.fullmatch(r"[a-f0-9]{64}", fingerprint)
            or source_schema != "omop_" + fingerprint[:12]
            or manifest.get("schema") != source_schema
            or manifest.get("contract", {}).get("cdm_version") != "5.4"):
        raise ValueError("OMOP 5.4 schema/fingerprint mismatch.")
    rows = manifest.get("contract", {}).get("rows", {})
    for table in SOURCE_COLUMNS:
        count = rows.get(table)
        detail = manifest.get("tables", {}).get(table, {})
        if (type(count) is not int or count < 0 or detail.get("matched") is not True
                or detail.get("actual_rows") != count
                or detail.get("expected_rows") != count or not detail.get("schema")):
            raise ValueError(f"Unverified source table: {table}")
    if rows["person"] < 1:
        raise ValueError("The publication must contain persons.")
    return rows


def age_on(birth, as_of):
    """Calendar birthday rule: February 29 birthdays advance on March 1."""
    return as_of.year - birth.year - ((as_of.month, as_of.day) < (birth.month, birth.day))


def latest_hba1c(rows, as_of):
    """Pure reference oracle; input rows are already standard LOINC/UCUM percent."""
    start = as_of - timedelta(days=364)
    valid = [r for r in rows if start <= r["measurement_date"] <= as_of
             and r["value_as_number"] is not None
             and math.isfinite(r["value_as_number"])
             and 0 < r["value_as_number"] <= 30]
    def order(row):
        stamp = row.get("measurement_datetime")
        if stamp is not None and hasattr(stamp, "isoformat"):
            stamp = stamp.isoformat()
        return row["measurement_date"], stamp or "", row["measurement_id"]
    return max(valid, key=order, default=None)


def inpatient_episodes(visits):
    """Pure reference oracle for one person's completed inpatient date intervals."""
    result = []
    for v in sorted(visits, key=lambda x: (x["start"], x["end"], x["visit_id"])):
        if v["end"] < v["start"]:
            raise ValueError("Visit ends before admission.")
        if result and v["start"] <= result[-1]["end"]:
            result[-1]["end"] = max(result[-1]["end"], v["end"])
            result[-1]["episode_id"] = min(result[-1]["episode_id"], v["visit_id"])
            result[-1]["visit_count"] += 1
        else:
            result.append({"episode_id": v["visit_id"], "start": v["start"],
                           "end": v["end"], "visit_count": 1})
    return result


def readmission_flags(episode, next_start, periods, as_of, death=None):
    followup = episode["end"] + timedelta(days=30)
    eligible = (followup <= as_of and (death is None or death > followup)
                and any(start <= episode["start"] and end >= followup
                        for start, end in periods))
    readmitted = eligible and next_start is not None and (
        episode["end"] < next_start <= followup)
    return int(eligible), int(readmitted)


def sql_contract(source, as_of=AS_OF):
    """Render Spark SQL against caller-owned, pinned source temp-view names."""
    day = date.fromisoformat(as_of)
    a = f"DATE '{day.isoformat()}'"
    window = f"date_sub({a}, 364)"
    s = lambda table: source[table]
    active = lambda alias: (f"{alias}.invalid_reason IS NULL AND {a} BETWEEN "
                            f"{alias}.valid_start_date AND {alias}.valid_end_date")
    concepts = f"""
        WITH source_code AS (
          SELECT concept_id FROM {s('concept')} c
          WHERE vocabulary_id='LOINC' AND concept_code='4548-4' AND {active('c')}
        )
        SELECT DISTINCT c.concept_id FROM {s('concept')} c
        WHERE c.standard_concept='S' AND c.domain_id='Measurement' AND {active('c')}
          AND (c.concept_id IN (SELECT concept_id FROM source_code)
            OR c.concept_id IN (
              SELECT r.concept_id_2 FROM {s('concept_relationship')} r
              JOIN source_code x ON x.concept_id=r.concept_id_1
              WHERE r.relationship_id='Maps to' AND {active('r')}))
    """
    unit = f"""SELECT concept_id FROM {s('concept')} c
        WHERE vocabulary_id='UCUM' AND concept_code='%' AND domain_id='Unit'
          AND standard_concept='S' AND {active('c')}"""
    t2d = f"""WITH root AS (
        SELECT concept_id FROM {s('concept')} c WHERE vocabulary_id='SNOMED'
          AND concept_code='44054006' AND standard_concept='S'
          AND domain_id='Condition' AND {active('c')}
        ), descendants AS (
          SELECT concept_id FROM root UNION
          SELECT descendant_concept_id FROM {s('concept_ancestor')} ca
          JOIN root r ON ca.ancestor_concept_id=r.concept_id
        )
        SELECT DISTINCT c.concept_id FROM {s('concept')} c
        JOIN descendants d ON c.concept_id=d.concept_id
        WHERE c.standard_concept='S' AND c.domain_id='Condition' AND {active('c')}"""
    inpatient = f"""SELECT concept_id FROM {s('concept')} c
        WHERE vocabulary_id='Visit' AND concept_code='9201'
          AND standard_concept='S' AND domain_id='Visit' AND {active('c')}"""
    patient = f"""
        WITH births AS (
          SELECT person_id, gender_concept_id,
            coalesce(to_date(birth_datetime),
              CASE WHEN month_of_birth IS NOT NULL AND day_of_birth IS NOT NULL
                   THEN make_date(year_of_birth,month_of_birth,day_of_birth) END) birth_date
          FROM {s('person')}
        ), ages AS (
          SELECT *, year({a})-year(birth_date) -
            CASE WHEN date_format({a},'MMdd') < date_format(birth_date,'MMdd')
                 THEN 1 ELSE 0 END age_years FROM births
        )
        SELECT *, CASE WHEN age_years IS NULL THEN 'Unknown'
          WHEN age_years < 18 THEN 'Under 18' WHEN age_years < 45 THEN '18-44'
          WHEN age_years < 65 THEN '45-64' ELSE '65+' END age_band
        FROM ages
    """
    diabetes = f"""
        WITH diagnosed AS (
          SELECT DISTINCT person_id FROM {s('condition_occurrence')}
          WHERE condition_concept_id IN ({t2d}) AND condition_start_date <= {a}
        ), ranked AS (
          SELECT m.*, row_number() OVER (PARTITION BY person_id
            ORDER BY measurement_date DESC, measurement_datetime DESC NULLS LAST,
                     measurement_id DESC) rn
          FROM {s('measurement')} m
          WHERE measurement_concept_id IN ({concepts})
            AND unit_concept_id IN ({unit})
            AND measurement_date BETWEEN {window} AND {a}
            AND value_as_number > 0 AND value_as_number <= 30
            AND NOT isnan(cast(value_as_number AS DOUBLE))
        ), cohort AS (
          SELECT p.person_id, {a} as_of_date,
            CASE WHEN EXISTS (SELECT 1 FROM {s('observation_period')} o
              WHERE o.person_id=p.person_id AND o.observation_period_start_date <= {window}
                AND o.observation_period_end_date >= {a}) THEN 1 ELSE 0 END eligible_flag,
            m.measurement_id, m.measurement_date latest_hba1c_date,
            cast(m.value_as_number AS DOUBLE) latest_hba1c_percent
          FROM {{dim_patient}} p JOIN diagnosed d ON p.person_id=d.person_id
          LEFT JOIN ranked m ON p.person_id=m.person_id AND m.rn=1
          WHERE p.age_years >= 18 AND NOT EXISTS (
            SELECT 1 FROM {s('death')} x WHERE x.person_id=p.person_id AND x.death_date <= {a})
        )
        SELECT *, CASE WHEN measurement_id IS NULL THEN 1 ELSE 0 END missing_result_flag,
          CASE WHEN eligible_flag=1 AND latest_hba1c_percent < 8 THEN 1 ELSE 0 END controlled_flag
        FROM cohort
    """
    encounter = f"""SELECT visit_occurrence_id, person_id, visit_concept_id,
        visit_start_date, visit_end_date,
        CASE WHEN visit_end_date <= {a} THEN datediff(visit_end_date,visit_start_date)
             END los_days
        FROM {s('visit_occurrence')} WHERE visit_start_date <= {a}"""
    episodes = f"""
        WITH ordered AS (
          SELECT *, max(visit_end_date) OVER (PARTITION BY person_id
            ORDER BY visit_start_date, visit_end_date, visit_occurrence_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) prior_max_end
          FROM {s('visit_occurrence')}
          WHERE visit_concept_id IN ({inpatient}) AND visit_start_date <= {a}
        ), marked AS (
          SELECT *, CASE WHEN prior_max_end IS NULL OR visit_start_date > prior_max_end
                         THEN 1 ELSE 0 END new_episode FROM ordered
        ), islands AS (
          SELECT *, sum(new_episode) OVER (PARTITION BY person_id
            ORDER BY visit_start_date,visit_end_date,visit_occurrence_id
            ROWS UNBOUNDED PRECEDING) island_id FROM marked
        ), merged AS (
          SELECT person_id, min(visit_occurrence_id) episode_id,
            min(visit_start_date) admission_date, max(visit_end_date) discharge_date,
            count(*) source_visit_count FROM islands GROUP BY person_id,island_id
        ), sequenced AS (
          SELECT *, lead(admission_date) OVER (PARTITION BY person_id
            ORDER BY admission_date,episode_id) next_admission_date FROM merged
        ), eligible AS (
          SELECT *, CASE WHEN date_add(discharge_date,30) <= {a}
            AND EXISTS (SELECT 1 FROM {s('observation_period')} o
              WHERE o.person_id=e.person_id
                AND o.observation_period_start_date <= e.admission_date
                AND o.observation_period_end_date >= date_add(e.discharge_date,30))
            AND NOT EXISTS (SELECT 1 FROM {s('death')} d WHERE d.person_id=e.person_id
              AND d.death_date <= date_add(e.discharge_date,30))
            THEN 1 ELSE 0 END eligible_flag FROM sequenced e
          WHERE discharge_date <= {a}
        )
        SELECT *, datediff(discharge_date,admission_date) los_days,
          CASE WHEN eligible_flag=1 AND next_admission_date > discharge_date
            AND next_admission_date <= date_add(discharge_date,30) THEN 1 ELSE 0 END readmitted_flag
        FROM eligible
    """
    dates = f"""SELECT calendar_date, year(calendar_date) calendar_year,
        month(calendar_date) month_number, date_format(calendar_date,'yyyy-MM') year_month
        FROM (SELECT explode(sequence(
          least({window}, coalesce((SELECT min(visit_start_date)
            FROM {s('visit_occurrence')} WHERE visit_start_date <= {a}), {a})),
          {a}, interval 1 day)) calendar_date)"""
    return {"hba_concepts": concepts, "unit_concepts": unit, "t2d_concepts": t2d,
            "inpatient_concepts": inpatient, "dim_patient": patient, "dim_date": dates,
            "fact_diabetes": diabetes, "fact_encounter": encounter,
            "fact_inpatient_episode": episodes}


def build_gold(spark, *, source, target, publication, current_workspace_name,
               as_of=AS_OF, organizer_publish=False):
    """Pin/validate a publication, build a NEW participant-local schema, then seal it.

    source/target are (workspace name, lakehouse name, schema name).
    Source requires SELECT only. Participants use a separate local lakehouse.
    The organizer bootstrap may explicitly publish a new schema in the source lakehouse.
    A failed target is quarantined: never reused or overwritten automatically.
    """
    source, target = tuple(source), tuple(target)
    src, dst = namespace(source), namespace(target)
    date.fromisoformat(as_of)
    if (target[0] != current_workspace_name
            or (source[:2] == target[:2] and not organizer_publish)
            or source == target or not target[2].startswith("gold_")):
        raise ValueError("Write only gold_* schemas in a separate current-workspace lakehouse.")
    expected = validate_manifest(publication, source[2])
    if spark.catalog.databaseExists(dst):
        raise ValueError("Target schema exists; use a new release schema. Never overwrite.")
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    prefix = "_hdaa_" + uuid.uuid4().hex
    views, names, versions, counts = [], {}, {}, {}

    def check(query, message):
        if spark.sql(query).first()[0] != 0:
            raise ValueError(message)

    def view(name, query):
        temp = prefix + "_" + name
        spark.sql(query).createOrReplaceTempView(temp)
        views.append(temp)
        return f"`{temp}`"

    try:
        for table, columns in SOURCE_COLUMNS.items():
            full = src + f".`{table}`"
            detail = spark.sql(f"DESCRIBE DETAIL {full}").first().asDict()
            if detail["format"].lower() != "delta":
                raise ValueError("Source must be Delta.")
            versions[table] = int(spark.sql(f"DESCRIBE HISTORY {full} LIMIT 1").first()["version"])
            names[table] = view(table, f"SELECT * FROM {full} VERSION AS OF {versions[table]}")
            frame = spark.table(names[table])
            if (not columns.issubset(frame.columns)
                    or frame.schema.jsonValue() != publication["tables"][table]["schema"]
                    or frame.count() != expected[table]):
                raise ValueError(f"Source schema/count reconciliation failed: {table}")
        keys = {"person": "person_id", "measurement": "measurement_id",
                "condition_occurrence": "condition_occurrence_id",
                "visit_occurrence": "visit_occurrence_id",
                "observation_period": "observation_period_id", "death": "person_id",
                "concept": "concept_id"}
        for table, key in keys.items():
            check(f"SELECT count(*)-count(DISTINCT {key}) FROM {names[table]}",
                  f"Duplicate or NULL key: {table}")
        for table in ("measurement", "condition_occurrence", "visit_occurrence",
                      "observation_period", "death"):
            check(f"""SELECT count(*) FROM {names[table]} f LEFT ANTI JOIN
                  {names['person']} p ON f.person_id=p.person_id""",
                  f"Orphan person reference: {table}")
        for table, start, end in (
                ("visit_occurrence", "visit_start_date", "visit_end_date"),
                ("observation_period", "observation_period_start_date", "observation_period_end_date")):
            check(f"SELECT count(*) FROM {names[table]} WHERE {start} IS NULL "
                  f"OR {end} IS NULL OR {end} < {start}", f"Invalid date interval: {table}")
        for table, column in (("measurement", "measurement_date"),
                              ("condition_occurrence", "condition_start_date"),
                              ("death", "death_date")):
            check(f"SELECT count(*) FROM {names[table]} WHERE {column} IS NULL",
                  f"Missing event date: {table}")
        check(f"""SELECT count(*) FROM {names['measurement']}
          WHERE measurement_datetime IS NOT NULL
            AND to_date(measurement_datetime) <> measurement_date""",
              "Measurement date/timestamp mismatch.")
        queries = sql_contract(names, as_of)
        for key in ("hba_concepts", "unit_concepts", "t2d_concepts", "inpatient_concepts"):
            if spark.sql(queries[key]).count() < 1:
                raise ValueError(f"Required active standard terminology absent: {key}")
        check(f"""SELECT count(*) FROM {names['measurement']}
          WHERE measurement_source_value='4548-4' AND
          (measurement_concept_id IS NULL OR unit_concept_id IS NULL OR
           measurement_concept_id NOT IN ({queries['hba_concepts']})
           OR unit_concept_id NOT IN ({queries['unit_concepts']}))""",
              "Source HbA1c is not mapped to standard LOINC / UCUM percent.")
        outputs = {}
        persisted = {}
        for table in OUTPUTS:
            query = queries[table].replace("{dim_patient}", outputs.get("dim_patient", ""))
            outputs[table] = view(table, query)
            counts[table] = spark.table(outputs[table]).count()
        model_contract({t: spark.table(v).schema.jsonValue() for t,v in outputs.items()})
        if counts["dim_patient"] != expected["person"]:
            raise ValueError("Person reconciliation failed.")
        if counts["fact_diabetes"] < 1:
            raise ValueError("No adult T2D cohort; release is not suitable for Lab 1.")
        check(f"SELECT count(*) FROM {outputs['dim_patient']} "
              f"WHERE birth_date > DATE '{as_of}' OR age_years < 0", "Future birth date.")
        for table, key in (("dim_patient", "person_id"), ("dim_date", "calendar_date"),
                           ("fact_diabetes", "person_id"),
                           ("fact_encounter", "visit_occurrence_id"),
                           ("fact_inpatient_episode", "episode_id")):
            check(f"SELECT count(*)-count(DISTINCT {key}) FROM {outputs[table]}",
                  f"Gold grain violation: {table}")
        check(f"""SELECT count(*) FROM {outputs['fact_diabetes']}
          WHERE controlled_flag > eligible_flag OR
            (missing_result_flag=1 AND controlled_flag=1)""", "HbA1c denominator violation.")
        check(f"""SELECT count(*) FROM {outputs['fact_inpatient_episode']}
          WHERE los_days < 0 OR readmitted_flag > eligible_flag""", "Episode denominator violation.")
        metrics = spark.sql(f"""SELECT count(*) adult_t2d,
          sum(eligible_flag) eligible_diabetes, sum(controlled_flag) controlled,
          sum(CASE WHEN eligible_flag=1 THEN missing_result_flag ELSE 0 END) missing_eligible
          FROM {outputs['fact_diabetes']}""").first().asDict()
        metrics.update(spark.sql(f"""SELECT count(*) inpatient_episodes,
          coalesce(sum(eligible_flag),0) eligible_episodes,
          coalesce(sum(readmitted_flag),0) readmissions,
          avg(los_days) average_los FROM {outputs['fact_inpatient_episode']}""").first().asDict())
        metrics["excluded_hba_numeric_rows"] = spark.sql(f"""
          SELECT count(*) FROM {names['measurement']}
          WHERE measurement_concept_id IN ({queries['hba_concepts']}) AND
            (value_as_number IS NULL OR value_as_number <= 0 OR value_as_number > 30
             OR isnan(cast(value_as_number AS DOUBLE)))""").first()[0]
        contract = {"version": CONTRACT_VERSION, "as_of": as_of, "source": list(source),
                    "input_fingerprint": publication["input_fingerprint"], "delta_versions": versions}
        fingerprint = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
        spark.sql(f"CREATE SCHEMA {dst}")
        for table in OUTPUTS:
            full = dst + f".`{table}`"
            frame = spark.table(outputs[table])
            frame.write.format("delta").mode("errorifexists").saveAsTable(full)
            expected_schema = frame.schema.jsonValue()
            for field in expected_schema["fields"]:
                field["nullable"] = True
            if (spark.table(full).count() != counts[table]
                    or spark.table(full).schema.jsonValue() != expected_schema):
                raise ValueError(f"Persisted Gold reconciliation failed: {table}")
            persisted[table] = {
                "count": counts[table], "schema": expected_schema,
                "delta_version": int(spark.sql(
                    f"DESCRIBE HISTORY {full} LIMIT 1").first()["version"]),
            }
        manifest = {"status": "PASS", "data_kind": "SYNTHETIC_TRAINING",
                    "clinical_readiness": "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
                    "contract": contract, "fingerprint": fingerprint,
                    "target": list(target), "counts": counts, "metrics": metrics,
                    "tables": persisted,
                    "published_workshop_release": False}
        spark.createDataFrame([(CONTRACT_VERSION, as_of, fingerprint, "PASS",
                                json.dumps(manifest, sort_keys=True))],
                              "contract_version string, as_of_date string, fingerprint string, "
                              "status string, manifest_json string").write.format("delta").mode(
                                  "errorifexists").saveAsTable(dst + ".`gold_build_manifest`")
        return manifest
    finally:
        for name in reversed(views):
            spark.catalog.dropTempView(name)


PUBLICATION_PATH = Path("/lakehouse/default/Files/r-compat/publication.json")


def model_contract(table_schemas=None):
    """Full portable model spec. Physical schemas/bindings resolve at runtime."""
    columns = {
        "dim_patient": [
            ("person_id", "int64"), ("gender_concept_id", "int64"),
            ("birth_date", "date"), ("age_years", "int64"), ("age_band", "string")],
        "dim_date": [
            ("calendar_date", "date"), ("calendar_year", "int64"),
            ("month_number", "int64"), ("year_month", "string")],
        "fact_diabetes": [
            ("person_id", "int64"), ("as_of_date", "date"), ("eligible_flag", "int64"),
            ("measurement_id", "int64"), ("latest_hba1c_date", "date"),
            ("latest_hba1c_percent", "double"), ("missing_result_flag", "int64"),
            ("controlled_flag", "int64")],
        "fact_encounter": [
            ("visit_occurrence_id", "int64"), ("person_id", "int64"),
            ("visit_concept_id", "int64"), ("visit_start_date", "date"),
            ("visit_end_date", "date"), ("los_days", "int64")],
        "fact_inpatient_episode": [
            ("person_id", "int64"), ("episode_id", "int64"), ("admission_date", "date"),
            ("discharge_date", "date"), ("source_visit_count", "int64"),
            ("next_admission_date", "date"),
            ("eligible_flag", "int64"), ("los_days", "int64"), ("readmitted_flag", "int64")],
    }
    keys = {"dim_patient": "person_id", "dim_date": "calendar_date",
            "fact_diabetes": "person_id", "fact_encounter": "visit_occurrence_id",
            "fact_inpatient_episode": "episode_id"}
    grains = {
        "dim_patient": "One synthetic OMOP person; age at fixed as-of.",
        "dim_date": "One contiguous calendar date.",
        "fact_diabetes": "One living adult ever-T2D person at as-of, eligible or not.",
        "fact_encounter": "One raw OMOP visit starting on/before as-of, all visit types.",
        "fact_inpatient_episode": "One completed merged inpatient episode, all patients/ages.",
    }
    visible = {"age_band", "calendar_date", "calendar_year", "month_number", "year_month"}
    tables = [{
        "name": table, "entity_name": table, "schema_binding": "resolved_gold_schema",
        "storage_mode": "directLake", "include_in_model": True,
        "grain": grains[table], "key": keys[table],
        "columns": [{
            "name": col, "source_column": col, "logical_type": typ,
            "spark_type": ("long" if col == "source_visit_count" else "integer")
                          if typ == "int64" else typ,
            "nullable": True,
            "model_data_type": {"int64": "Int64", "date": "DateTime", "double": "Double",
                                "string": "String"}[typ],
            "hidden": col not in visible, "summarize_by": "none",
            "description": f"{col}: {grains[table]} See hdaa-gold-v1 clinical definitions.",
        } for col, typ in cols],
    } for table, cols in columns.items()]
    if table_schemas is not None:
        for table in tables:
            actual = {f["name"]: f for f in table_schemas[table["name"]]["fields"]}
            if set(actual) != {c["name"] for c in table["columns"]}:
                raise ValueError("Published Gold columns do not match the model contract.")
            for column in table["columns"]:
                column["spark_type"] = actual[column["name"]]["type"]
                column["nullable"] = actual[column["name"]]["nullable"]
            table["spark_schema"] = table_schemas[table["name"]]
    relationships = []
    for fact in ("fact_diabetes", "fact_encounter", "fact_inpatient_episode"):
        relationships.append({
            "name": "patient_to_" + fact, "one_table": "dim_patient", "one_column": "person_id",
            "many_table": fact, "many_column": "person_id", "cardinality": "oneToMany",
            "cross_filter_direction": "single", "active": True,
        })
    for fact, column in (("fact_diabetes", "as_of_date"),
                         ("fact_encounter", "visit_start_date"),
                         ("fact_inpatient_episode", "discharge_date")):
        relationships.append({
            "name": "calendar_to_" + fact, "one_table": "dim_date",
            "one_column": "calendar_date", "many_table": fact, "many_column": column,
            "cardinality": "oneToMany", "cross_filter_direction": "single", "active": True,
        })
    specs = [
        ("Patient Count", "dim_patient", "COALESCE(COUNTROWS('dim_patient'), 0)", "#,##0",
         "All synthetic persons; calendar filters do not change this dimension count.", "Q01"),
        ("Encounter Count", "fact_encounter", "COALESCE(COUNTROWS('fact_encounter'), 0)", "#,##0",
         "All raw OMOP visits selected by visit-start date, not merged episodes.", "Q02"),
        ("30-Day Readmission Rate", "fact_inpatient_episode",
         "DIVIDE(SUM('fact_inpatient_episode'[readmitted_flag]), "
         "SUM('fact_inpatient_episode'[eligible_flag]))", "0.0%",
         "Eligible completed merged inpatient episodes, all patients, by discharge date. "
         "Complete 30-day observation; death through day 30 excluded; blank if denominator zero.",
         "Q03"),
        ("HbA1c Control", "fact_diabetes",
         "DIVIDE(SUM('fact_diabetes'[controlled_flag]), SUM('fact_diabetes'[eligible_flag]))",
         "0.0%", "Eligible adult living T2D snapshot with latest valid HbA1c <8%; "
         "missing eligible results remain in denominator; blank if denominator zero.", "Q04"),
        ("Average LOS", "fact_inpatient_episode", "AVERAGE('fact_inpatient_episode'[los_days])",
         '0.0 "days"', "Mean calendar days of completed merged inpatient episodes by discharge "
         "date, including readmission-ineligible episodes. Same-day stay is zero.", "Q05"),
        ("Adult T2D Count", "fact_diabetes", "COALESCE(COUNTROWS('fact_diabetes'), 0)", "#,##0",
         "All living adult ever-T2D persons in the selected as-of snapshot.", "Q06"),
        ("Eligible Diabetes Count", "fact_diabetes",
         "COALESCE(SUM('fact_diabetes'[eligible_flag]), 0)", "#,##0",
         "Snapshot patients with one observation interval spanning all 365 dates.", "Q04"),
        ("Controlled Diabetes Count", "fact_diabetes",
         "COALESCE(SUM('fact_diabetes'[controlled_flag]), 0)", "#,##0",
         "Eligible snapshot patients with latest valid percent HbA1c strictly below 8.", "Q04"),
        ("Missing Eligible HbA1c Count", "fact_diabetes",
         "COALESCE(CALCULATE(SUM('fact_diabetes'[missing_result_flag]), "
         "KEEPFILTERS('fact_diabetes'[eligible_flag] = 1)), 0)", "#,##0",
         "Eligible snapshot persons lacking a valid in-window standard percent HbA1c.", "Q04"),
        ("Eligible Inpatient Episode Count", "fact_inpatient_episode",
         "COALESCE(SUM('fact_inpatient_episode'[eligible_flag]), 0)", "#,##0",
         "Completed index episodes with full 30-day observation and no death through follow-up.",
         "Q03"),
        ("Readmission Count", "fact_inpatient_episode",
         "COALESCE(SUM('fact_inpatient_episode'[readmitted_flag]), 0)", "#,##0",
         "Eligible index episodes with next inpatient admission in days 1 through 30.", "Q03"),
    ]
    return {
        "contract_version": CONTRACT_VERSION, "data_kind": "SYNTHETIC_TRAINING",
        "clinical_readiness": "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
        "schema_parameter": "resolved_gold_schema", "as_of_parameter": "resolved_as_of",
        "source_binding": "Single schema-enabled Lakehouse; resolve endpoint/OneLake at runtime",
        "tables": tables, "relationships": relationships,
        "measures": [{"name": n, "table": t, "expression": e, "format_string": f,
                      "description": d, "display_folder": "HDAA KPIs" if i < 5 else "QA",
                      "reference_query": q}
                     for i, (n,t,e,f,d,q) in enumerate(specs)],
        "date_table": {"table": "dim_date", "column": "calendar_date",
                       "calendar_filter_does_not_filter_patient_count": True},
        "excluded_tables": [{
            "name": "gold_build_manifest", "include_in_model": False,
            "grain": "One successfully sealed Gold build",
            "columns": [{"name": n, "logical_type": "string", "spark_type": "string",
                         "nullable": True} for n in (
                "contract_version", "as_of_date", "fingerprint", "status", "manifest_json")],
        }],
        "synonyms": {"HbA1c": ["A1c", "glycated hemoglobin"],
                     "T2D": ["type 2 diabetes"], "LOS": ["length of stay"]},
        "agent_scope": "Aggregate-only; prefer explicit model measures; clarify relative dates.",
        "report_required_measures": [
            "Patient Count", "HbA1c Control", "30-Day Readmission Rate"],
        "live_validation_status": "NOT_VERIFIED",
    }


def _runtime_names():
    import notebookutils
    context = notebookutils.runtime.context
    workspace = context["currentWorkspaceName"]
    lakehouse = context["defaultLakehouseName"]
    if (not workspace or not lakehouse or
            context.get("defaultLakehouseWorkspaceName", workspace) != workspace):
        raise ValueError("Attach the organizer's local publication Lakehouse.")
    return workspace, lakehouse


def target_schema(source_schema, as_of, source_fingerprint):
    date.fromisoformat(as_of)
    policy = {"version": CONTRACT_VERSION, "source_schema": source_schema,
              "source_fingerprint": source_fingerprint, "as_of": as_of}
    digest = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    return "gold_" + digest[:16]


def _existing(spark, source, target, publication, as_of):
    src, dst = namespace(source), namespace(target)
    manifest_table = dst + ".`gold_build_manifest`"
    if not spark.catalog.tableExists(manifest_table):
        raise ValueError("Existing Gold schema is unsealed; use reviewed reset, never overwrite.")
    rows = spark.table(manifest_table).collect()
    if len(rows) != 1 or rows[0]["status"] != "PASS":
        raise ValueError("Existing Gold manifest is not a single PASS record.")
    manifest = json.loads(rows[0]["manifest_json"])
    contract = manifest.get("contract", {})
    if (manifest.get("status") != "PASS"
            or manifest.get("data_kind") != "SYNTHETIC_TRAINING"
            or manifest.get("target") != list(target)
            or contract.get("version") != CONTRACT_VERSION
            or contract.get("as_of") != as_of
            or contract.get("source") != list(source)
            or contract.get("input_fingerprint") != publication["input_fingerprint"]):
        raise ValueError("Existing Gold policy/source identity is incompatible.")
    fingerprint = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
    if (manifest.get("fingerprint") != fingerprint
            or rows[0]["fingerprint"] != fingerprint
            or rows[0]["contract_version"] != CONTRACT_VERSION
            or rows[0]["as_of_date"] != as_of):
        raise ValueError("Existing Gold manifest identity changed.")
    expected = validate_manifest(publication, source[2])
    for table in SOURCE_COLUMNS:
        full = src + f".`{table}`"
        version = int(spark.sql(f"DESCRIBE HISTORY {full} LIMIT 1").first()["version"])
        frame = spark.table(full)
        if (version != contract["delta_versions"].get(table)
                or frame.count() != expected[table]
                or frame.schema.jsonValue() != publication["tables"][table]["schema"]):
            raise ValueError(f"Source publication changed since Gold build: {table}")
    listed = {r["tableName"] for r in spark.sql(f"SHOW TABLES IN {dst}").collect()
              if not r["isTemporary"]}
    if listed != set(OUTPUTS) | {"gold_build_manifest"}:
        raise ValueError("Unexpected/missing tables in owned Gold schema.")
    if set(manifest.get("tables", {})) != set(OUTPUTS):
        raise ValueError("Existing Gold table validation metadata is incomplete.")
    for table in OUTPUTS:
        full = dst + f".`{table}`"
        saved = manifest["tables"][table]
        frame = spark.table(full)
        version = int(spark.sql(f"DESCRIBE HISTORY {full} LIMIT 1").first()["version"])
        if (frame.count() != saved["count"] or saved["count"] != manifest["counts"][table]
                or frame.schema.jsonValue() != saved["schema"]
                or version != saved["delta_version"]):
            raise ValueError(f"Existing Gold table changed: {table}")
    return manifest


def publish_gold(spark, source_schema, as_of=AS_OF):
    """Self-contained organizer bootstrap entrypoint; no unexplained overwrite.

    Requires the publisher's publication.json in the default Lakehouse Files/r-compat.
    Return keys are documented in workshop/bootstrap-interface.md.
    """
    workspace, lakehouse = _runtime_names()
    source = (workspace, lakehouse, source_schema)
    namespace(source)
    publication = json.loads(PUBLICATION_PATH.read_text(encoding="utf-8"))
    validate_manifest(publication, source_schema)
    schema = target_schema(source_schema, as_of, publication["input_fingerprint"])
    target = (workspace, lakehouse, schema)
    if spark.catalog.databaseExists(namespace(target)):
        manifest = _existing(spark, source, target, publication, as_of)
        reused = True
    else:
        manifest = build_gold(spark, source=source, target=target,
                              publication=publication, as_of=as_of,
                              current_workspace_name=workspace, organizer_publish=True)
        reused = False
    spec = model_contract({t: d["schema"] for t,d in manifest["tables"].items()})
    spec["resolved_binding"] = {"workspace_name": workspace, "lakehouse_name": lakehouse,
                                "schema_name": schema, "as_of": as_of}
    for table in spec["tables"]:
        table["schema_name"] = schema
    return {
        "status": "PASS", "schema": schema,
        "table_counts": {**manifest["counts"], "gold_build_manifest": 1},
        "fingerprint": manifest["fingerprint"], "reused": reused,
        "kpi_contract": {
            "version": CONTRACT_VERSION, "as_of": as_of,
            "clinical_readiness": "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
            "data_kind": "SYNTHETIC_TRAINING", "hba1c_control_threshold_percent": 8,
            "hba1c_control_comparison": "<", "hba1c_window_inclusive_days": 365,
            "missing_eligible_results_in_denominator": True,
            "inpatient_visit_vocabulary_code": "9201", "readmission_followup_days": 30,
            "readmission_scope": "ALL_PATIENTS_COMPLETED_MERGED_INPATIENT_EPISODES",
            "los_unit": "CALENDAR_DAYS", "published_workshop_release": False,
        },
        "model_contract": spec,
        "metrics": manifest["metrics"], "manifest": manifest,
    }
