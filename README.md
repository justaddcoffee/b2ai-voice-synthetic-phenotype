# b2ai-voice-synthetic-phenotype

Reproducibly generate a **synthetic Bridge2AI-Voice `phenotype/` dataset** that matches the
PhysioNet [`b2ai-voice` v3.1.0](https://physionet.org/content/b2ai-voice/3.1.0/) release
layout - built **entirely from public sources, with no Data Use Agreement (DUA)**.

It exists so a developer can build and test a **TSV -> GA4GH Phenopacket** ingest against
realistic, correctly-structured data **before** being credentialed for the real (controlled)
Bridge2AI-Voice data. Because every value here is synthetic and every input is public, this
dataset is freely shareable. Point the same ingest at the real `phenotype/` later to run for
production.

> **This is synthetic, public-derived data.** The *real* Bridge2AI-Voice data is credentialed
> and governed by a PhysioNet DUA - it must **not** be sent through public LLM APIs and is
> Bedrock-/Azure-only + credentialed-users-only. None of those constraints apply to this repo.

## What it produces

A `phenotype/` tree of **52 tables** (each a `.tsv` plus a sibling `.json` data dictionary),
in the v3.1.0 layout:

```
phenotype/
├── demographics/demographics.tsv (+ .json)
├── diagnosis/        <- one file per condition: parkinsons_disease, control, anxiety, depression, laryngeal_cancer, ...
├── questionnaire/    <- phq9, gad7_anxiety, vhi10, panas, ...
├── enrollment/  confounders/  task/
└── pediatric/  pediatric_questionnaire/
```

- Every TSV is keyed by **`participant_id` + `session_id`** (sessions normalized to `ses-baseline`).
- Each `.json` dictionary is **nested** and ReproSchema-grounded:
  `{ "<schema>": { "description", "url", "data_elements": { "<col>": { "question", "datatype",
  "valueType", "choices": [reproschema choice objects], "termURL" } } } }`. The `url`/`termURL`
  point at the genuine public [`sensein/b2ai-redcap2rs`](https://github.com/sensein/b2ai-redcap2rs)
  instrument definitions, so column names and answer choices come from the real instruments.

A pre-generated copy lives in [`output/phenotype/`](output/phenotype/); regenerate it anytime
with the notebook or the one-liner below.

## Provenance (all public, pinned)

The generator (`make_b2ai_synth_phenotype.py`) mirrors the lightweight parts of
`b2aiprep.prepare.dataset.BIDSDataset._construct_phenotype_from_reproschema` (without importing
the heavy `senselab`/audio stack) and reads three public inputs from
[`sensein/b2aiprep`](https://github.com/sensein/b2aiprep), pinned at commit
**`45b2f532bebdd6c0c0244bf323c1ac1ccc536a40`** (2026-06-03):

| Input | Path in b2aiprep |
|---|---|
| Synthetic values | `data/sdv_redcap_synthetic_data_1000_rows.csv` |
| Field/table mapping | `src/b2aiprep/prepare/resources/bids_field_organization.csv` |
| Data-dictionary source | `src/b2aiprep/redcap2rs/activities/**` (ReproSchema) |

## Quickstart

**Notebook (recommended):** open
[`notebooks/generate_synthetic_phenotype.ipynb`](notebooks/generate_synthetic_phenotype.ipynb)
and run all cells. It clones b2aiprep at the pinned commit, installs pinned deps, runs the
generator, and verifies the output.

**One-liner:**

```bash
git clone https://github.com/sensein/b2aiprep /tmp/b2aiprep
git -C /tmp/b2aiprep checkout 45b2f532bebdd6c0c0244bf323c1ac1ccc536a40
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
./.venv/bin/python make_b2ai_synth_phenotype.py \
    --repo /tmp/b2aiprep --out output/phenotype --summary output/build_summary.json
```

Tested with **Python 3.13.5** and **pandas 3.0.3**. A clean-room run (fresh clone at the pinned
commit + fresh venv) reproduces a byte-for-byte identical 52-table tree.

## Known limitations (read before building the ingest)

- **Graceful degradation (19 tables).** Some tables (e.g. `anxiety`, `depression`, `control`,
  `bipolar_disorder`, the `pediatric_*` set - full list in
  [`output/build_summary.json`](output/build_summary.json) under `fallback_tables`) had no
  mapped values in the public synthetic RedCap CSV, so they get the **full correct column
  structure + real ReproSchema dictionaries** but only 20 minimal synthetic fallback rows. The
  structure (the part the ingest is written against) is complete for every table;
  `missing_metadata` is 0.
- **Longitudinal not exercised.** Every participant has a single `ses-baseline` session here.
  The keys (`participant_id` + `session_id`) structurally support multiple sessions per
  participant, but the sample rows don't include that case - build and test the ingest's
  multi-session handling (one Phenopacket per participant, time-stamped) deliberately, since
  this data won't surface bugs in it.
- Values are synthetic and not clinically coherent across tables (a participant's rows are not a
  consistent "patient"). Fine for structural/ingest development; not for analysis.

## License

MIT (see `LICENSE`). Note: this license covers the generator code and docs here; the upstream
`sensein/b2aiprep` inputs carry their own license/terms.
