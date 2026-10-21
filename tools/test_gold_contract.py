"""Offline Gold clinical-boundary, safety, SQL and native-packaging tests."""

import copy
from datetime import date, datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workshop.gold import (AS_OF, CONTRACT_VERSION, OUTPUTS, SOURCE_COLUMNS, age_on,
                           build_gold, inpatient_episodes, latest_hba1c, namespace,
                           readmission_flags, sql_contract, validate_manifest)
import hdaa_gold


def publication():
    schema = {"type": "struct", "fields": [
        {"name": "fixture_key", "type": "long", "nullable": True, "metadata": {}}]}
    return {
        "status": "PASS", "schema": "omop_" + "a" * 12,
        "input_fingerprint": "a" * 64, "data_kind": "SYNTHETIC_TRAINING",
        "clinical_readiness": "CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED",
        "contract": {"cdm_version": "5.4", "rows": {t: 1 for t in SOURCE_COLUMNS}},
        "tables": {t: {"matched": True, "actual_rows": 1, "expected_rows": 1,
                       "schema": copy.deepcopy(schema)} for t in SOURCE_COLUMNS},
    }


class ClinicalBoundaryTests(unittest.TestCase):
    def test_adult_boundary_and_leap_birthday(self):
        self.assertEqual(age_on(date(2008, 10, 1), date(2026, 10, 1)), 18)
        self.assertEqual(age_on(date(2008, 10, 2), date(2026, 10, 1)), 17)
        self.assertEqual(age_on(date(2008, 2, 29), date(2026, 2, 28)), 17)
        self.assertEqual(age_on(date(2008, 2, 29), date(2026, 3, 1)), 18)

    def result(self, ident, day, value=7.0, stamp=None):
        return {"measurement_id": ident, "measurement_date": day,
                "value_as_number": value, "measurement_datetime": stamp}

    def test_latest_date_then_timestamp_then_id_and_nulls_last(self):
        day = date.fromisoformat(AS_OF)
        rows = [self.result(99, day), self.result(2, day, stamp=datetime(2026,10,1,8)),
                self.result(3, day, stamp=datetime(2026,10,1,8)),
                self.result(100, day-timedelta(days=1), stamp=datetime(2026,9,30,23))]
        self.assertEqual(latest_hba1c(rows, day)["measurement_id"], 3)
        self.assertEqual(latest_hba1c(list(reversed(rows)), day)["measurement_id"], 3)

    def test_window_is_365_dates_and_rejects_invalid_or_future_values(self):
        day = date.fromisoformat(AS_OF)
        first = day - timedelta(days=364)
        self.assertEqual(first, date(2025,10,2))
        valid = self.result(1, first, 30)
        rows = [valid, self.result(2, first-timedelta(days=1)),
                self.result(3, day+timedelta(days=1))]
        for n, value in enumerate((None, float("nan"), float("inf"), 0, -1, 30.001), 4):
            rows.append(self.result(n, day, value))
        self.assertEqual(latest_hba1c(rows, day), valid)
        self.assertIsNone(latest_hba1c(rows[1:], day))

    def test_transitive_overlaps_and_same_day_transfers_use_running_max(self):
        day = date(2026, 1, 1)
        visits = [
            {"visit_id": 9, "start": day, "end": day+timedelta(days=10)},
            {"visit_id": 5, "start": day+timedelta(days=2), "end": day+timedelta(days=3)},
            {"visit_id": 7, "start": day+timedelta(days=5), "end": day+timedelta(days=7)},
            {"visit_id": 2, "start": day+timedelta(days=10), "end": day+timedelta(days=11)},
            {"visit_id": 8, "start": day+timedelta(days=12), "end": day+timedelta(days=12)},
        ]
        episodes = inpatient_episodes(list(reversed(visits)))
        self.assertEqual(len(episodes), 2)
        self.assertEqual(episodes[0]["episode_id"], 2)
        self.assertEqual(episodes[0]["visit_count"], 4)
        self.assertEqual((episodes[0]["end"]-episodes[0]["start"]).days, 11)
        self.assertEqual((episodes[1]["end"]-episodes[1]["start"]).days, 0)

    def test_ongoing_transfer_is_not_a_completed_index_episode(self):
        asof = date.fromisoformat(AS_OF)
        visits = [{"visit_id": 1, "start": asof-timedelta(days=3), "end": asof},
                  {"visit_id": 2, "start": asof, "end": asof+timedelta(days=2)}]
        episodes = inpatient_episodes(visits)
        self.assertEqual(len(episodes), 1)
        self.assertEqual([e for e in episodes if e["end"] <= asof], [])

    def test_day_30_included_day_31_excluded_and_same_day_not_readmission(self):
        start = date(2026,1,1)
        episode = {"start": start, "end": start+timedelta(days=2)}
        end = episode["end"]
        periods = [(start, end+timedelta(days=90))]
        for gap, expected in ((0,0), (1,1), (30,1), (31,0)):
            self.assertEqual(readmission_flags(episode, end+timedelta(days=gap),
                                              periods, end+timedelta(days=30)),
                             (1, expected))

    def test_censoring_death_and_observation_apply_even_with_early_readmission(self):
        start = date(2026,1,1)
        episode = {"start": start, "end": start}
        followup = start+timedelta(days=30)
        full = [(start,followup)]
        early = start+timedelta(days=1)
        self.assertEqual(readmission_flags(episode,early,full,followup-timedelta(days=1)), (0,0))
        self.assertEqual(readmission_flags(episode,early,full,followup,death=followup), (0,0))
        self.assertEqual(readmission_flags(episode,early,full,followup,
                                          death=followup+timedelta(days=1)), (1,1))
        self.assertEqual(readmission_flags(episode,None,full,followup), (1,0))
        adjacent = [(start,start+timedelta(days=15)),
                    (start+timedelta(days=16),followup)]
        self.assertEqual(readmission_flags(episode,early,adjacent,followup), (0,0))

    def test_invalid_interval_is_not_silently_swapped(self):
        with self.assertRaises(ValueError):
            inpatient_episodes([{"visit_id": 1, "start": date(2026,1,2),
                                 "end": date(2026,1,1)}])


class SqlAndSafetyTests(unittest.TestCase):
    def setUp(self):
        self.source = ("Shared", "Foundation", "omop_" + "a"*12)
        self.names = {t: namespace(self.source) + f".`{t}`" for t in SOURCE_COLUMNS}
        self.queries = sql_contract(self.names)

    def test_manifest_requires_core_publication_not_source_population_guess(self):
        good = publication()
        self.assertEqual(validate_manifest(good, self.source[2])["person"], 1)
        for mutation in (
                lambda p: p.update(status="RUNNING"),
                lambda p: p.update(data_kind="REAL"),
                lambda p: p["contract"].update(cdm_version="5.3"),
                lambda p: p["tables"]["measurement"].update(actual_rows=2),
                lambda p: p.update(input_fingerprint="b"*64),
                lambda p: p["contract"]["rows"].update(person=0)):
            bad = copy.deepcopy(good)
            mutation(bad)
            with self.subTest(bad=bad["status"]), self.assertRaises(ValueError):
                validate_manifest(bad, self.source[2])

    def test_identifiers_cannot_break_out_of_quoted_namespace(self):
        self.assertEqual(namespace(("A B", "Lake", "gold_test")), "`A B`.`Lake`.`gold_test`")
        for parts in (("w","l","gold_x; DROP TABLE x"), ("w`evil","l","gold_x"),
                      ("w","l",""), ("w","l","gold_x\n"), ("w","l")):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                namespace(parts)

    def test_participant_rejects_shared_or_nonlocal_writes_before_spark_access(self):
        spark = MagicMock()
        for target in (("Shared","Foundation","gold_a"), ("Other","Local","gold_a"),
                       ("Learner","Local","omop_a")):
            with self.assertRaises(ValueError):
                build_gold(spark, source=self.source, target=target,
                           publication=publication(), current_workspace_name="Learner")
        spark.sql.assert_not_called()

    def test_unexplained_existing_schema_is_rejected_without_writes(self):
        spark = MagicMock()
        spark.catalog.databaseExists.return_value = True
        with self.assertRaisesRegex(ValueError, "exists"):
            build_gold(spark, source=self.source, target=("Learner","Local","gold_a"),
                       publication=publication(), current_workspace_name="Learner")
        spark.sql.assert_not_called()

    def test_standard_mapping_and_unit_contract_not_just_source_string(self):
        self.assertIn("4548-4", self.queries["hba_concepts"])
        self.assertIn("relationship_id='Maps to'", self.queries["hba_concepts"])
        self.assertIn("standard_concept='S'", self.queries["hba_concepts"])
        self.assertIn("domain_id='Measurement'", self.queries["hba_concepts"])
        self.assertIn("vocabulary_id='UCUM'", self.queries["unit_concepts"])
        self.assertIn("concept_code='%'", self.queries["unit_concepts"])
        self.assertIn("44054006", self.queries["t2d_concepts"])
        self.assertIn("descendant_concept_id", self.queries["t2d_concepts"])
        self.assertIn("concept_code='9201'", self.queries["inpatient_concepts"])

    def test_latest_and_missing_denominator_are_explicit_in_rendered_sql(self):
        query = self.queries["fact_diabetes"]
        self.assertIn("measurement_datetime DESC NULLS LAST", query)
        self.assertIn("measurement_id DESC", query)
        self.assertIn("date_sub(DATE '2026-10-01', 364)", query)
        self.assertIn("LEFT JOIN ranked", query)
        self.assertIn("latest_hba1c_percent < 8", query)
        self.assertIn("missing_result_flag", query)
        self.assertNotIn("WHERE measurement_id IS NOT NULL", query)

    def test_transfer_islands_merge_ongoing_visits_before_completed_filter(self):
        query = self.queries["fact_inpatient_episode"]
        self.assertIn("max(visit_end_date) OVER", query)
        self.assertIn("visit_start_date > prior_max_end", query)
        self.assertNotIn("visit_end_date <= DATE", query)
        self.assertIn("visit_start_date <= DATE '2026-10-01'", query)
        self.assertLess(query.index("lead(admission_date)"), query.index("WHERE discharge_date"))
        self.assertIn("next_admission_date <= date_add(discharge_date,30)", query)
        self.assertIn("death_date <= date_add(e.discharge_date,30)", query)
        self.assertIn("datediff(discharge_date,admission_date)", query)

    def test_analytical_date_is_validated_before_sql_rendering(self):
        with self.assertRaises(ValueError):
            sql_contract(self.names, "2026-10-01'; DROP TABLE x")


class BootstrapAdapterTests(unittest.TestCase):
    def setUp(self):
        self.pub = publication()
        self.source = ("Organizer", "Foundation", self.pub["schema"])
        self.schema = hdaa_gold.target_schema(self.source[2], AS_OF,
                                              self.pub["input_fingerprint"])
        self.target = ("Organizer", "Foundation", self.schema)
        contract = {"version": CONTRACT_VERSION, "as_of": AS_OF, "source": list(self.source),
                    "input_fingerprint": self.pub["input_fingerprint"],
                    "delta_versions": {t: 0 for t in SOURCE_COLUMNS}}
        fingerprint = hashlib.sha256(json.dumps(contract,sort_keys=True).encode()).hexdigest()
        shape = self.pub["tables"]["person"]["schema"]
        specs = {t["name"]: t for t in hdaa_gold.model_contract()["tables"]}
        self.manifest = {
            "status": "PASS", "data_kind": "SYNTHETIC_TRAINING", "contract": contract,
            "fingerprint": fingerprint, "target": list(self.target),
            "counts": {t: 1 for t in OUTPUTS}, "metrics": {"eligible_diabetes": 1},
            "tables": {t: {"count": 1, "schema": {"type": "struct", "fields": [
                {"name": c["name"], "type": c["spark_type"], "nullable": True, "metadata": {}}
                for c in specs[t]["columns"]]}, "delta_version": 0}
                       for t in OUTPUTS},
        }
        self.spark = MagicMock()
        self.spark.catalog.databaseExists.return_value = True
        self.spark.catalog.tableExists.return_value = True
        self.source_changed = self.output_changed = False

        def sql(query):
            answer = MagicMock()
            version = 0
            if query.startswith("DESCRIBE HISTORY"):
                if namespace(self.source) in query and self.source_changed:
                    version = 1
                if namespace(self.target) in query and self.output_changed:
                    version = 1
                answer.first.return_value = {"version": version}
            elif query.startswith("SHOW TABLES"):
                answer.collect.return_value = [
                    {"tableName": t, "isTemporary": False}
                    for t in (*OUTPUTS,"gold_build_manifest")]
            return answer

        def table(name):
            frame = MagicMock()
            if name.endswith(".`gold_build_manifest`"):
                frame.collect.return_value = [{
                    "status": "PASS", "fingerprint": fingerprint,
                    "as_of_date": AS_OF, "contract_version": CONTRACT_VERSION,
                    "manifest_json": json.dumps(self.manifest)}]
            frame.count.return_value = 1
            target_table = name.rsplit(".`",1)[-1].rstrip("`")
            frame.schema.jsonValue.return_value = (
                self.manifest["tables"][target_table]["schema"]
                if namespace(self.target) in name and target_table in OUTPUTS else shape)
            return frame
        self.spark.sql.side_effect = sql
        self.spark.table.side_effect = table

    def call(self):
        path = MagicMock()
        path.read_text.return_value = json.dumps(self.pub)
        with patch.object(hdaa_gold,"PUBLICATION_PATH",path), patch.object(
                hdaa_gold,"_runtime_names",return_value=self.source[:2]):
            return hdaa_gold.publish_gold(self.spark,self.source[2])

    def test_default_target_changes_for_asof_source_or_policy(self):
        self.assertNotEqual(self.schema, hdaa_gold.target_schema(
            self.source[2],"2026-09-30",self.pub["input_fingerprint"]))
        self.assertNotEqual(self.schema, hdaa_gold.target_schema(
            self.source[2],AS_OF,"b"*64))
        with patch.object(hdaa_gold,"CONTRACT_VERSION","hdaa-gold-v2"):
            self.assertNotEqual(self.schema, hdaa_gold.target_schema(
                self.source[2],AS_OF,self.pub["input_fingerprint"]))

    def test_sealed_unchanged_rerun_revalidates_and_is_json_serializable(self):
        result = self.call()
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(result["schema"],self.schema)
        self.assertTrue(result["reused"])
        self.assertEqual(result["table_counts"],{t: 1 for t in (*OUTPUTS, "gold_build_manifest")})
        self.assertEqual(result["model_contract"]["resolved_binding"]["schema_name"], self.schema)
        json.dumps(result)
        self.assertTrue(all(not call.args[0].startswith("CREATE")
                            for call in self.spark.sql.call_args_list))

    def test_changed_output_version_is_rejected_even_with_identical_counts(self):
        self.output_changed = True
        with self.assertRaisesRegex(ValueError,"Gold table changed"):
            self.call()

    def test_changed_source_version_is_rejected_even_with_identical_counts(self):
        self.source_changed = True
        with self.assertRaisesRegex(ValueError,"Source publication changed"):
            self.call()

    def test_partial_target_is_never_overwritten(self):
        self.spark.catalog.tableExists.return_value = False
        with self.assertRaisesRegex(ValueError,"unsealed"):
            self.call()
        self.spark.sql.assert_not_called()

    def test_new_build_uses_explicit_organizer_exception_and_returns_contract(self):
        self.spark.catalog.databaseExists.return_value = False
        with patch.object(hdaa_gold,"build_gold",return_value=self.manifest) as build:
            result = self.call()
        self.assertFalse(result["reused"])
        self.assertTrue(build.call_args.kwargs["organizer_publish"])
        self.assertEqual(build.call_args.kwargs["target"],self.target)
        self.assertEqual(result["kpi_contract"]["hba1c_control_comparison"],"<")


class NativeAssetsTests(unittest.TestCase):
    def test_native_notebooks_have_unique_logical_ids_valid_cells_and_exact_resources(self):
        folders = sorted((ROOT/"workshop"/"notebooks").glob("*.Notebook"))
        self.assertEqual(len(folders),4)
        ids = []
        canonical = (ROOT/"workshop"/"gold.py").read_bytes()
        implementation = (ROOT/"tools"/"hdaa_gold.py").read_bytes()
        for folder in folders:
            platform = json.loads((folder/".platform").read_text(encoding="utf-8"))
            self.assertEqual(platform["metadata"]["type"],"Notebook")
            self.assertEqual(platform["config"]["version"],"2.0")
            ids.append(str(uuid.UUID(platform["config"]["logicalId"])))
            source = (folder/"notebook-content.py").read_text(encoding="utf-8")
            self.assertTrue(source.startswith("# Fabric notebook source"))
            self.assertIn('"dependencies": {}',source)
            self.assertGreaterEqual(source.count("# MARKDOWN "),3)
            self.assertIn("WHY",source)
            compile(source,str(folder/"notebook-content.py"),"exec")
            self.assertEqual((folder/"Resources"/"builtin"/"gold.py").read_bytes(),canonical)
            self.assertEqual((folder/"Resources"/"builtin"/"hdaa_gold.py").read_bytes(),implementation)
            for block in source.split("# METADATA ********************")[1:]:
                lines = [line[7:] for line in block.splitlines() if line.startswith("# META ")]
                json.loads("\n".join(lines))
        self.assertEqual(len(ids),len(set(ids)))

    def test_machine_contract_references_existing_columns_and_exact_dax_names(self):
        contract = json.loads((ROOT/"workshop"/"model-contract.json").read_text(encoding="utf-8"))
        self.assertEqual(contract,hdaa_gold.model_contract())
        tables = {t["name"]: t for t in contract["tables"]}
        self.assertEqual(set(tables),set(OUTPUTS))
        for rel in contract["relationships"]:
            for side in ("one","many"):
                self.assertIn(rel[side+"_column"],
                              {c["name"] for c in tables[rel[side+"_table"]]["columns"]})
            self.assertEqual(rel["cross_filter_direction"],"single")
        dax = (ROOT/"workshop"/"model"/"measures.dax").read_text(encoding="utf-8")
        normalized = re.sub(r"\s+","",dax)
        for measure in contract["measures"]:
            self.assertIn(re.sub(r"\s+","",measure["name"]+"="+measure["expression"]),normalized)

    def test_document_links_resolve_without_environment_bindings(self):
        for path in (ROOT/"workshop").rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)",text):
                if "://" in link or link.startswith("#"):
                    continue
                relative = link.split("#")[0]
                with self.subTest(path=path.name,link=link):
                    self.assertTrue((path.parent/relative).exists())


if __name__ == "__main__":
    unittest.main()
