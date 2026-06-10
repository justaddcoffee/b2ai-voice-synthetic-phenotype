# Recipe: regenerate the synthetic `phenotype/` tree

All inputs are public; nothing here touches credentialed Bridge2AI-Voice data.

## Inputs (from `sensein/b2aiprep`, pinned commit `45b2f532bebdd6c0c0244bf323c1ac1ccc536a40`)
- `data/sdv_redcap_synthetic_data_1000_rows.csv` — public synthetic values
- `src/b2aiprep/prepare/resources/bids_field_organization.csv` — source-column -> table/field map
- `src/b2aiprep/redcap2rs/activities/**` — ReproSchema instrument definitions (the data dictionaries)

## Exact commands
```bash
# 1. public source, pinned
git clone https://github.com/sensein/b2aiprep /tmp/b2aiprep
git -C /tmp/b2aiprep checkout 45b2f532bebdd6c0c0244bf323c1ac1ccc536a40

# 2. isolated env (Python 3.13.5, pandas 3.0.3)
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt

# 3. generate
./.venv/bin/python make_b2ai_synth_phenotype.py \
  --repo /tmp/b2aiprep \
  --out output/phenotype \
  --summary output/build_summary.json
# -> "Wrote 52 phenotype tables to output/phenotype"
```

## Verify
```bash
# every TSV's columns must equal its JSON dict's data_elements, and include participant_id + session_id
./.venv/bin/python - <<'PY'
import json, pathlib, pandas as pd
bad = []
for tsv in pathlib.Path('output/phenotype').rglob('*.tsv'):
    cols = list(pd.read_csv(tsv, sep='\t', nrows=1, dtype=str).columns)
    d = json.load(open(tsv.with_suffix('.json')))
    elems = list(d[next(iter(d))]['data_elements'])
    if cols != elems or not {'participant_id','session_id'}.issubset(cols):
        bad.append(str(tsv))
print('bad_tables', bad)   # expect: bad_tables []
PY
```

## Notes
- Heavy `senselab`/torch audio stack is intentionally avoided — only `pandas` is needed.
- 19 tables fall back to 20 minimal synthetic rows (no source values in the synthetic CSV) but
  keep full column structure + real dictionaries; see `output/build_summary.json` -> `fallback_tables`.
- A clean-room run (fresh clone at the pinned commit + fresh venv) reproduces an identical 52-table tree.
