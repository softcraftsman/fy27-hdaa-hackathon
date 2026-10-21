"""Review local sample-to-vocabulary mapping eligibility without emitting rows."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from validate_vocabulary import COLUMNS, InspectionError, converter_requirements


@dataclass(frozen=True)
class Concept:
    identifier: int
    code: str
    vocabulary: str
    domain: str
    standard: str
    invalid: str
    concept_class: str


@dataclass(frozen=True)
class Branch:
    name: str
    table: str
    source_vocabularies: tuple
    target_vocabulary: str
    target_domain: str
    lookup_vocabularies: tuple
    lookup_domain: str = ""


# Filters mirror the pinned v540 event SQL for Synthea 3.3.0.
BRANCHES = (
    Branch("condition", "conditions", ("SNOMED", "ICD10CM"), "SNOMED", "Condition",
           ("SNOMED", "ICD10CM"), "Condition"),
    Branch("condition_as_observation", "conditions", (), "SNOMED", "Observation",
           ("SNOMED",), "Observation"),
    Branch("allergy_as_observation", "allergies", (), "SNOMED", "Observation",
           ("SNOMED",), "Observation"),
    Branch("observation_as_measurement", "observations", ("LOINC",), "", "Measurement", ("LOINC",)),
    Branch("observation", "observations", (), "LOINC", "Observation", ("LOINC",), "Observation"),
    Branch("procedure", "procedures", ("SNOMED", "HCPCS"), "SNOMED", "Procedure", ("SNOMED", "HCPCS")),
    Branch("procedure_as_measurement", "procedures", ("SNOMED",), "", "Measurement", ("SNOMED",)),
    Branch("device", "devices", ("SNOMED",), "SNOMED", "Device", ("SNOMED",)),
    Branch("medication", "medications", (), "RxNorm", "Drug", ("RxNorm",)),
    Branch("immunization", "immunizations", (), "CVX", "Drug", ("CVX",)),
)


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def table_rows(folder, table):
    columns = COLUMNS[table].split()
    with (folder / (table.upper() + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter="\t")
        if next(rows, None) != columns:
            raise InspectionError(f"Unexpected merged schema in {table}.")
        for row in rows:
            if len(row) != len(columns):
                raise InspectionError(f"Malformed merged record in {table}; values withheld.")
            yield row


def concept_from(row):
    return Concept(int(row[0]), row[6], row[3], row[2], row[5], row[9], row[4])


def matching_targets(branch, code, by_code, mappings, targets):
    sources = by_code.get(code, ())
    if branch.lookup_vocabularies and not any(
        source.vocabulary in branch.lookup_vocabularies
        and (not branch.lookup_domain or source.domain == branch.lookup_domain)
        for source in sources
    ):
        return set()
    eligible = set()
    for source in sources:
        if branch.source_vocabularies and source.vocabulary not in branch.source_vocabularies:
            continue
        for identifier in mappings.get(source.identifier, ()):
            target = targets.get(identifier)
            if (target is not None and not target.invalid and target.standard == "S"
                    and (not branch.target_domain or target.domain == branch.target_domain)
                    and (not branch.target_vocabulary or target.vocabulary == branch.target_vocabulary)):
                eligible.add(identifier)
    return eligible


def scan_relationships(rows, source_ids, all_ids):
    mappings = defaultdict(set)
    missing = Counter()
    relevant_missing = Counter()
    count = 0
    for row in rows:
        count += 1
        source, target = int(row[0]), int(row[1])
        active_map = row[2].lower() == "maps to" and not row[5]
        if source not in all_ids:
            missing["concept_id_1"] += 1
        if target not in all_ids:
            missing["concept_id_2"] += 1
            if active_map and source in source_ids:
                relevant_missing["active_map_target"] += 1
        if active_map and source in source_ids and target in all_ids:
            mappings[source].add(target)
    return mappings, dict(missing), dict(relevant_missing), count


def review(args):
    report = {
        "status": "RUNNING", "started_utc": datetime.now(timezone.utc).isoformat(),
        "converter_commit": "9ee6eb1b933c70af7b80711332aa92327af1f7c5",
        "limitations": [
            "Mapping eligibility only: actual patient, encounter, provider and SQL joins are not executed.",
            "Matches use the pinned event SQL filters and the concept/active Maps to path.",
            "Code comparisons use exact CSV strings; SQL collation and upstream reader normalization need live verification.",
            "source_to_concept_map is assumed empty, as in a fresh upstream CDM schema.",
            "Eligible source rows are not predicted OMOP row counts; joins and one-to-many mappings can change counts.",
            "Historical source values, clinical timing, values and final cohort definitions require clinical ETL validation.",
            "Global export reference gaps are reported, not silently repaired or removed.",
        ],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)

    def save(stage):
        report["stage"] = stage
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({"stage": stage, "status": report["status"]}), flush=True)

    save("verify_inputs")
    try:
        manifest = json.loads((args.vocabulary / "merge-manifest.json").read_text(encoding="utf-8"))
        sample = json.loads((args.sample / "sample-manifest.json").read_text(encoding="utf-8"))
        if manifest.get("merge_status") != "PASS" or sample.get("status") != "PASS":
            raise InspectionError("Successful vocabulary merge and source sample manifests are required.")
        report["vocabulary_manifest_sha256"] = fingerprint(args.vocabulary / "merge-manifest.json")
        report["sample_manifest_sha256"] = fingerprint(args.sample / "sample-manifest.json")
        report["vocabulary_table_sha256"] = {}
        for table in COLUMNS:
            digest = fingerprint(args.vocabulary / (table.upper() + ".csv"))
            if digest != manifest["tables"][table]["sha256"]:
                raise InspectionError(f"Merged {table} fingerprint differs from its manifest.")
            report["vocabulary_table_sha256"][table] = digest
        source_folder = args.sample / sample["converter_staging"]
        counts = {}
        units_by_code = Counter()
        values = set()
        for table in sorted({branch.table for branch in BRANCHES}):
            path = source_folder / (table + ".csv")
            if fingerprint(path) != sample["tables"][table]["sha256"]:
                raise InspectionError(f"Sample {table} fingerprint differs from its manifest.")
            counts[table] = Counter()
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    counts[table][row["CODE"]] += 1
                    if table == "observations":
                        units_by_code[(row["CODE"], row["UNITS"])] += 1
                        values.add(row["VALUE"])
        codes = set().union(*(set(counter) for counter in counts.values()))
        units = {unit for _, unit in units_by_code if unit}
        interesting_codes = codes | units | values | {"44054006", "4548-4", "17856-6"}
        required_ids, _, _ = converter_requirements(args.converter_source)
        sql_folder = args.converter_source / "inst" / "sql" / "sql_server" / "cdm_version" / "v540"
        report["converter_sql_sha256"] = {
            path.name: fingerprint(path) for path in sorted(sql_folder.glob("*.sql"))
        }
        save("scan_source_concepts")
        all_ids = set()
        by_code = defaultdict(list)
        ingredient_ids = set()
        for row in table_rows(args.vocabulary, "concept"):
            identifier = int(row[0])
            all_ids.add(identifier)
            if row[6] in interesting_codes:
                by_code[row[6]].append(concept_from(row))
            if row[3] == "RxNorm" and row[4] == "Ingredient":
                ingredient_ids.add(identifier)
        source_ids = {concept.identifier for group in by_code.values() for concept in group}
        report["concepts"] = {
            "total": len(all_ids), "candidate_source_concepts": len(source_ids),
            "missing_scanned_converter_literals": len(required_ids - all_ids),
        }
        save("scan_merged_mapping_relationships")
        mappings, missing, relevant_missing, relationship_rows = scan_relationships(
            table_rows(args.vocabulary, "concept_relationship"), source_ids, all_ids,
        )
        report["relationships"] = {
            "rows": relationship_rows, "missing_endpoint_reference_counts": missing,
            "candidate_source_missing_active_map_targets": relevant_missing,
        }
        target_ids = {identifier for group in mappings.values() for identifier in group}
        targets = {}
        for row in table_rows(args.vocabulary, "concept"):
            if int(row[0]) in target_ids:
                concept = concept_from(row)
                targets[concept.identifier] = concept
        save("evaluate_event_mapping_filters")
        branches = {}
        eligible_by_table = defaultdict(set)
        eligible_by_branch = {}
        relevant_targets = set()
        drug_targets = set()
        for branch in BRANCHES:
            matched = {}
            for code in counts[branch.table]:
                identifiers = matching_targets(branch, code, by_code, mappings, targets)
                if identifiers:
                    matched[code] = identifiers
                    relevant_targets.update(identifiers)
                    if branch.target_domain == "Drug":
                        drug_targets.update(identifiers)
            eligible_by_branch[branch.name] = matched
            eligible_by_table[branch.table].update(matched)
            branches[branch.name] = {
                "source_table": branch.table, "distinct_source_codes": len(counts[branch.table]),
                "eligible_codes": len(matched),
                "eligible_source_rows": sum(counts[branch.table][code] for code in matched),
                "codes_with_multiple_targets": sum(len(group) > 1 for group in matched.values()),
            }
        report["branches"] = branches
        report["source_tables"] = {
            table: {
                "rows": sum(counter.values()), "distinct_codes": len(counter),
                "eligible_rows_in_reviewed_branches": sum(counter[code] for code in eligible_by_table[table]),
                "rows_without_reviewed_branch": sum(
                    count for code, count in counter.items() if code not in eligible_by_table[table]
                ),
            } for table, counter in counts.items()
        }
        unit_branch = Branch("units", "observations", ("UCUM",), "UCUM", "", ())
        mapped_units = {
            unit for unit in units if matching_targets(unit_branch, unit, by_code, mappings, targets)
        }
        measurement_codes = eligible_by_branch["observation_as_measurement"]
        hba1c_codes = {"4548-4", "17856-6"}
        hba1c_rows = sum(counts["observations"][code] for code in hba1c_codes)
        hba1c_eligible = sum(
            counts["observations"][code] for code in hba1c_codes if code in measurement_codes
        )
        hba1c_units_mapped = sum(
            count for (code, unit), count in units_by_code.items()
            if code in hba1c_codes and code in measurement_codes and unit in mapped_units
        )
        report["measurement_units"] = {
            "measurement_source_rows": sum(
                count for (code, _), count in units_by_code.items() if code in measurement_codes
            ),
            "rows_with_mapped_units": sum(
                count for (code, unit), count in units_by_code.items()
                if code in measurement_codes and unit in mapped_units
            ),
            "rows_without_unit_value": sum(
                count for (code, unit), count in units_by_code.items()
                if code in measurement_codes and not unit
            ),
        }
        diabetes_targets = eligible_by_branch["condition"].get("44054006", set())
        report["core_scenario"] = {
            "type_2_diabetes_source_rows": counts["conditions"]["44054006"],
            "type_2_diabetes_matching_targets": len(diabetes_targets),
            "hba1c_source_rows": hba1c_rows,
            "hba1c_mapping_eligible_rows": hba1c_eligible,
            "hba1c_rows_with_mapped_units": hba1c_units_mapped,
        }
        save("review_relevant_hierarchy")
        missing_relevant_ancestors = 0
        missing_drug_ancestors = 0
        missing_diabetes_descendants = 0
        drugs_with_ingredients = set()
        ancestor_rows = 0
        for row in table_rows(args.vocabulary, "concept_ancestor"):
            ancestor_rows += 1
            ancestor, descendant = int(row[0]), int(row[1])
            if descendant in relevant_targets and ancestor not in all_ids:
                missing_relevant_ancestors += 1
                if descendant in drug_targets:
                    missing_drug_ancestors += 1
            if ancestor in diabetes_targets and descendant not in all_ids:
                missing_diabetes_descendants += 1
            if descendant in drug_targets and ancestor in ingredient_ids:
                drugs_with_ingredients.add(descendant)
        report["hierarchy"] = {
            "rows": ancestor_rows,
            "missing_ancestors_of_eligible_targets": missing_relevant_ancestors,
            "missing_ancestors_of_drug_targets": missing_drug_ancestors,
            "missing_descendants_under_diabetes_targets": missing_diabetes_descendants,
            "eligible_drug_targets": len(drug_targets),
            "drug_targets_with_rxnorm_ingredient_ancestor": len(drugs_with_ingredients),
            "drug_targets_without_rxnorm_ingredient_ancestor": len(drug_targets - drugs_with_ingredients),
        }
        report["global_reference_gaps"] = {
            table: details["missing_concept_reference_counts"]
            for table, details in manifest["tables"].items()
            if details["missing_concept_reference_counts"]
        }
        scenario_passed = (
            bool(diabetes_targets) and hba1c_rows > 0
            and hba1c_rows == hba1c_eligible == hba1c_units_mapped
            and not (required_ids - all_ids)
        )
        report["scenario_mapping_gate"] = "PASS" if scenario_passed else "FAIL"
        report["status"] = "REVIEW_REQUIRED" if scenario_passed else "FAIL"
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        save("complete")
        print(json.dumps({
            "status": report["status"], "scenario_mapping_gate": report["scenario_mapping_gate"],
            "source_tables": report["source_tables"], "core_scenario": report["core_scenario"],
            "hierarchy": report["hierarchy"],
        }), flush=True)
        return 0 if scenario_passed else 1
    except (InspectionError, OSError, UnicodeError, csv.Error, ValueError, KeyError) as error:
        report["status"] = "FAIL"
        report["error_type"] = type(error).__name__
        report["error"] = (
            str(error) if isinstance(error, InspectionError)
            else "Mapping review failed; raw exception values withheld."
        )
        save(report.get("stage", "failed"))
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vocabulary", type=Path, required=True)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--converter-source", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    return review(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
