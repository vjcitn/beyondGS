# beyondGS

Possible replacement for a google sheet protocol in a bioc package

---

Claude sonnet was asked on 2 Aug 2026

Let's define a protocol to solve the following problem for Bioconductor BenchHub.  The package requires a google sheet to manage records about benchmarking outcomes.  Google sheets are not admissible data resources for the project.  Suppose the data in the sheet is in CSV format and initialized in a github repo under a given organization.  Can we use github actions and pull request approval processes to facilitate contributions of new records to the outcomes table?

---

Textual response:  

Yes — this is a solid pattern and is basically how many curated bioinformatics resources (e.g., some Bioconductor annotation hubs, community metadata registries) already work. Git gives you free versioning/audit trail that Sheets doesn't, and GitHub Actions can encode the validation Sheets can't enforce.

Repo layout
Keep data/outcomes.csv as the canonical table, with a machine-readable schema (schema.json or a validation script) defining required columns, types, allowed enums, and uniqueness keys (e.g., benchmark_id + method + dataset must be unique). To avoid merge conflicts on one growing file, consider accepting new records as individual files in submissions/*.csv (one row each) that a bot script merges into the master table on merge — this also makes diffs trivially reviewable.

Contribution flow

Contributor forks/branches, adds a row (or a submissions/ file) via PR.
A GitHub Action (pull_request trigger, or pull_request_target if you need it to run with write access on fork PRs — be careful with that) runs a validation script (R or Python) that checks schema conformance, type/enum correctness, uniqueness against existing records, and required provenance fields (submitter, date, session info, source accession, etc.).
The Action fails the check if validation fails, giving inline PR comments/annotations pointing at the bad row.
If a submissions/ fragment model is used, a second job regenerates the merged outcomes.csv and pushes it back to the PR branch (or verifies it was regenerated correctly), so the diff a reviewer sees is exactly the new row(s).

Review/merge governance

CODEOWNERS pointing at data/ so BenchHub maintainers are auto-requested as reviewers.
Branch protection on main: required status check (the validation Action) + required approving review(s) before merge is allowed. No direct pushes.
Squash merge so each accepted record is one clean commit — full audit trail of who added what, when, reviewed by whom.
For corrections to existing rows (rather than new additions), consider requiring an explicit type: correction label and disallowing silent edits/deletions in the default flow, so the history stays append-only and auditable; deletions/corrections get extra scrutiny.

Consumption by BenchHub
The package shouldn't read live HEAD — pin to a tagged release or specific commit SHA for reproducibility. On merge to main, a release Action can tag a new version (and optionally push a snapshot to Zenodo for a DOI). BenchHub then fetches via BiocFileCache/pins against the pinned raw GitHub URL or release asset, which satisfies Bioconductor's expectations for stable, versioned external data much better than a live Sheet ever could.

Nice-to-have: a GitHub Issue Form template that structures the submission (dropdowns/required fields) and a companion Action that converts the issue into a properly formatted PR automatically, cutting down on malformed first submissions.

Want me to write this up as a design doc (with the actual Action YAML and validation script) as a deliverable, or is this enough to move forward with?

Yes, please set up a design doc and yaml + script.

...

Now the workflows, CODEOWNERS, and issue template.

Ran a command
Ran a command

Now let's build a sample submission bundle and end-to-end test the validate/promote scripts.

Updated tasks, ran a command
Updated tasks, ran a command

Now let's test a bad bundle (bad FK reference) to confirm validation catches it, then promote the good one and confirm CSVs update correctly.


Both integrity checks work as intended. Now let's clean up the stray bad.json in the outputs copy (can't delete there, so I'll overwrite it as an inert placeholder and exclude it from the final zip) and write the design doc.


Now zip the repo skeleton, excluding the scratch bad.json.


Zip is clean and complete. Let me mark tasks done and present the files.


I grounded this in BenchHub's actual architecture (Trio, Submission_Master, the five sheet tabs, writeSubmission()/submitTrioSubmission()) rather than a generic template. The zip is a working repo skeleton: JSON schemas for all five tables plus the submission bundle, the two Python scripts (validated end-to-end — schema errors, dangling foreign keys, silent-overwrite detection, and duplicate-outcome warnings all fire correctly, and a clean submission promotes and archives correctly), both Action workflows, CODEOWNERS, and a no-R issue-form fallback. Design doc lays out the full protocol and flags three open questions (PAT scope, issue-form bot, deprecation policy) that need a maintainer decision before this ships.
