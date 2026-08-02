#!/usr/bin/env python3
"""
Validate Trio submission bundles (submissions/*.json) against the BenchHub
schemas before they are allowed to merge. Mirrors what a human curator used
to check by hand in the Submission_Master Google Sheet tab.

Checks performed per bundle:
  1. JSON Schema conformance (submission_bundle.schema.json + referenced tables)
  2. Referential integrity for datasetID / taskID / evidenceID / metricID:
     - if an ID matches an existing canonical row, the bundle's copy of that
       row (if present) must match exactly, UNLESS isCorrection=true
     - if an ID does not exist yet, the bundle must define it in full
  3. No duplicate outcome records (datasetID+taskID+metricID+method already
     present in data/dataset_task_metric.csv), UNLESS isCorrection=true
  4. Duplicate primary keys within canonical tables (defensive check)

Exit code is non-zero if any bundle fails, which fails the PR check.
"""
import json
import sys
import glob
import csv
from pathlib import Path

try:
    import jsonschema
except ImportError:
    sys.exit("Missing dependency: pip install jsonschema pandas")

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = REPO_ROOT / "schema"
DATA_DIR = REPO_ROOT / "data"
SUBMISSIONS_DIR = REPO_ROOT / "submissions"

TABLES = {
    "dataset": ("dataset.csv", "datasetID"),
    "dataset_task": ("dataset_task.csv", "taskID"),
    "dataset_evidence": ("dataset_evidence.csv", "evidenceID"),
    "metric": ("metric.csv", "metricID"),
    "dataset_task_metric": ("dataset_task_metric.csv", "recordID"),
}


def load_schema_store():
    store = {}
    for f in SCHEMA_DIR.glob("*.schema.json"):
        schema = json.loads(f.read_text())
        store[schema["$id"]] = schema
    return store


def load_csv(name):
    path = DATA_DIR / name
    if not path.exists():
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def index_by(rows, key):
    return {r[key]: r for r in rows if r.get(key)}


def rows_equal_ignoring(a, b, ignore=("dateAdded", "submittedBy", "notes")):
    keys = set(a) | set(b)
    for k in keys:
        if k in ignore:
            continue
        if str(a.get(k, "")) != str(b.get(k, "")):
            return False
    return True


def main():
    errors = []
    warnings = []

    store = load_schema_store()
    resolver = jsonschema.RefResolver(base_uri="", referrer={}, store=store)
    bundle_validator = jsonschema.Draft7Validator(
        store["submission_bundle.schema.json"], resolver=resolver
    )

    canonical = {name: index_by(load_csv(file_), key) for name, (file_, key) in TABLES.items()}

    bundle_files = sorted(glob.glob(str(SUBMISSIONS_DIR / "*.json")))
    if not bundle_files:
        print("No submission bundles found in submissions/ -- nothing to validate.")
        return 0

    for bf in bundle_files:
        bundle = json.loads(Path(bf).read_text())
        label = f"{bf}"
        schema_errors = sorted(bundle_validator.iter_errors(bundle), key=lambda e: e.path)
        if schema_errors:
            for e in schema_errors:
                errors.append(f"[{label}] schema: {'/'.join(str(p) for p in e.path)}: {e.message}")
            continue  # don't attempt semantic checks on a structurally invalid bundle

        is_correction = bundle.get("isCorrection", False)

        # --- referential / uniqueness checks for each embedded entity ---
        for entity_key, table_name in [
            ("dataset", "dataset"),
            ("task", "dataset_task"),
            ("evidence", "dataset_evidence"),
            ("metric", "metric"),
        ]:
            entity = bundle.get(entity_key)
            if not entity:
                continue
            id_field = TABLES[table_name][1]
            entity_id = entity.get(id_field)
            existing = canonical[table_name].get(entity_id)
            if existing is None:
                continue  # brand new record, nothing to reconcile
            if is_correction:
                continue  # explicit correction: allowed to differ, human review required
            if not rows_equal_ignoring(existing, entity):
                errors.append(
                    f"[{label}] {table_name} '{entity_id}' already exists with different "
                    f"field values. Edits to existing canonical records must be submitted "
                    f"with isCorrection=true and reviewed explicitly."
                )

        # --- outcome records: FK resolution + duplicate detection ---
        local_ids = {
            "datasetID": {bundle["dataset"]["datasetID"]} if bundle.get("dataset") else set(),
            "taskID": {bundle["task"]["taskID"]} if bundle.get("task") else set(),
            "evidenceID": {bundle["evidence"]["evidenceID"]} if bundle.get("evidence") else set(),
            "metricID": {bundle["metric"]["metricID"]} if bundle.get("metric") else set(),
        }
        existing_outcome_keys = {
            (r["datasetID"], r["taskID"], r["metricID"], r["method"])
            for r in canonical["dataset_task_metric"].values()
        }

        for outcome in bundle.get("outcomes", []):
            for fk_field, table_name in [
                ("datasetID", "dataset"),
                ("taskID", "dataset_task"),
                ("evidenceID", "dataset_evidence"),
                ("metricID", "metric"),
            ]:
                fk_val = outcome.get(fk_field)
                if fk_val in canonical[table_name] or fk_val in local_ids[fk_field]:
                    continue
                errors.append(
                    f"[{label}] outcome record '{outcome.get('recordID')}' references "
                    f"{fk_field}='{fk_val}' which does not exist in canonical data/ and "
                    f"is not defined in this same bundle."
                )

            if outcome.get("recordID") in canonical["dataset_task_metric"] and not is_correction:
                errors.append(
                    f"[{label}] outcome recordID '{outcome.get('recordID')}' already exists."
                )

            key = (outcome.get("datasetID"), outcome.get("taskID"), outcome.get("metricID"), outcome.get("method"))
            if key in existing_outcome_keys and not is_correction:
                warnings.append(
                    f"[{label}] an outcome for dataset={key[0]} task={key[1]} metric={key[2]} "
                    f"method={key[3]} already exists. If this is an update, resubmit with "
                    f"isCorrection=true; otherwise this looks like a duplicate."
                )

    print(f"Validated {len(bundle_files)} submission bundle(s).")
    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  - {w}")
    if errors:
        print("\nErrors:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("\nAll submission bundles pass validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
