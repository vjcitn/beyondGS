#!/usr/bin/env python3
"""
Promote validated Trio submission bundles into the canonical CSV tables.

Runs on merge to main (after PR review + validate_submission.py have both
passed). Mirrors the manual step where a BenchHub maintainer copied an
approved Submission_Master row into the Dataset / DatasetTask /
DatasetEvidence / DatasetTaskMetric / Metric sheets.

For each submissions/*.json bundle:
  - append dataset/task/evidence/metric rows to their canonical CSVs, but
    only if the ID is not already present (new records only; corrections
    are applied by overwriting the matching row when isCorrection=true)
  - append outcome rows to data/dataset_task_metric.csv
  - move the bundle file to submissions/archive/

This script assumes validate_submission.py has already been run and passed;
it does not re-validate.
"""
import json
import sys
import glob
import csv
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
SUBMISSIONS_DIR = REPO_ROOT / "submissions"
ARCHIVE_DIR = SUBMISSIONS_DIR / "archive"

TABLES = {
    "dataset": ("dataset.csv", "datasetID"),
    "dataset_task": ("dataset_task.csv", "taskID"),
    "dataset_evidence": ("dataset_evidence.csv", "evidenceID"),
    "metric": ("metric.csv", "metricID"),
}
OUTCOME_FILE, OUTCOME_KEY = "dataset_task_metric.csv", "recordID"


def load_csv(path):
    if not path.exists():
        return [], []
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        return reader.fieldnames or [], list(reader)


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})


def upsert(path, key_field, new_row, allow_overwrite):
    fieldnames, rows = load_csv(path)
    if not fieldnames:
        fieldnames = list(new_row.keys())
    idx = next((i for i, r in enumerate(rows) if r.get(key_field) == new_row.get(key_field)), None)
    if idx is None:
        rows.append(new_row)
        action = "added"
    elif allow_overwrite:
        rows[idx] = new_row
        action = "updated"
    else:
        action = "skipped (already exists)"
    write_csv(path, fieldnames, rows)
    return action


def main():
    bundle_files = sorted(glob.glob(str(SUBMISSIONS_DIR / "*.json")))
    if not bundle_files:
        print("No submission bundles to promote.")
        return 0

    summary = []
    for bf in bundle_files:
        bundle = json.loads(Path(bf).read_text())
        is_correction = bundle.get("isCorrection", False)

        for entity_key, table_name in [
            ("dataset", "dataset"),
            ("task", "dataset_task"),
            ("evidence", "dataset_evidence"),
            ("metric", "metric"),
        ]:
            entity = bundle.get(entity_key)
            if not entity:
                continue
            file_, key_field = TABLES[table_name]
            action = upsert(DATA_DIR / file_, key_field, entity, allow_overwrite=is_correction)
            summary.append(f"{table_name}: {entity.get(key_field)} -> {action}")

        for outcome in bundle.get("outcomes", []):
            action = upsert(DATA_DIR / OUTCOME_FILE, OUTCOME_KEY, outcome, allow_overwrite=is_correction)
            summary.append(f"dataset_task_metric: {outcome.get(OUTCOME_KEY)} -> {action}")

        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.move(bf, ARCHIVE_DIR / Path(bf).name)
        summary.append(f"archived {Path(bf).name}")

    print(f"Promoted {len(bundle_files)} submission bundle(s):")
    for line in summary:
        print(f"  - {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
