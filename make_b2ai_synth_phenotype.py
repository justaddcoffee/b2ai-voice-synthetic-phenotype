#!/usr/bin/env python3
"""Generate a synthetic Bridge2AI Voice phenotype/ tree from public b2aiprep data.

This intentionally mirrors the lightweight parts of
``b2aiprep.prepare.dataset.BIDSDataset._construct_phenotype_from_reproschema``:
it reads the public synthetic RedCap CSV, the bundled ReproSchema activity
items, and ``bids_field_organization.csv``.  It does not import the full
``BIDSDataset`` module because that imports the audio/ML dependency stack at
module import time.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import argparse
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd


RAW_BASE_URL = "https://raw.githubusercontent.com/sensein/b2ai-redcap2rs"
BASELINE_SESSION_ID = "ses-baseline"


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def get_commit_sha(reproschema_root: Path) -> str:
    sha_file = reproschema_root / "commit_sha.txt"
    if sha_file.is_file():
        return sha_file.read_text(encoding="utf-8").strip()
    return ""


def raw_url(commit_sha: str, rel_path: Path) -> str:
    ref = commit_sha or "main"
    return f"{RAW_BASE_URL}/{ref}/{rel_path.as_posix()}"


def build_activity_payload(
    activity_path: Path,
    reproschema_root: Path,
    commit_sha: str,
) -> tuple[str, dict[str, Any]]:
    activity_json = read_json(activity_path)
    activity_id = activity_json["id"]
    activity_rel = activity_path.relative_to(reproschema_root)
    order = list(activity_json.get("ui", {}).get("order", []))

    for additional_item in activity_json.get("ui", {}).get("addProperties", []):
        item_name = additional_item.get("isAbout")
        if item_name and item_name.startswith("items/") and item_name not in order:
            order.append(item_name)

    data_elements: dict[str, dict[str, Any]] = {}
    for item_rel in order:
        item_path = (activity_path.parent / item_rel).resolve()
        if not item_path.is_file():
            continue

        item_json = read_json(item_path)
        element_id = item_json.get("id") or Path(item_rel).stem
        response_options = item_json.get("responseOptions", {}) or {}
        value_type = response_options.get("valueType")
        datatype = response_options.get("datatype") or value_type
        item_rel_to_repo = item_path.relative_to(reproschema_root)

        element_payload: dict[str, Any] = {
            "description": "",
            "question": item_json.get("question"),
            "datatype": datatype,
            "choices": response_options.get("choices"),
            "termURL": raw_url(commit_sha, item_rel_to_repo),
            "valueType": value_type,
        }
        for key, value in response_options.items():
            if key in {"choices", "valueType", "datatype"}:
                continue
            element_payload[key] = value

        data_elements[element_id] = element_payload

    return activity_id, {
        "description": "",
        "url": raw_url(commit_sha, activity_rel),
        "data_elements": data_elements,
    }


def load_reproschema(reproschema_root: Path) -> dict[str, dict[str, Any]]:
    schema_file = reproschema_root / "b2ai-redcap2rs" / "b2ai-redcap2rs_schema"
    protocol = read_json(schema_file)
    commit_sha = get_commit_sha(reproschema_root)
    activities: dict[str, dict[str, Any]] = {}

    for rel in protocol.get("ui", {}).get("order", []):
        activity_path = (schema_file.parent / rel).resolve()
        if not activity_path.is_file():
            continue
        activity_id, payload = build_activity_payload(
            activity_path=activity_path,
            reproschema_root=reproschema_root,
            commit_sha=commit_sha,
        )
        activities[activity_id] = payload
    return activities


def checkbox_columns(columns: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = defaultdict(list)
    pattern = re.compile(r"^(?P<base>.+?)___(?P<suffix>.+)$")
    for column in columns:
        match = pattern.match(column)
        if match:
            result[match.group("base")].append(column)
    return result


def id_element(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "question": {"en": description},
        "datatype": "xsd:string",
        "valueType": "xsd:string",
        "choices": None,
        "termURL": None,
    }


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False


def first_non_empty(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column in row.index and not is_missing(row[column]) and str(row[column]) != "":
            return str(row[column])
    return BASELINE_SESSION_ID


def ordered_output(df: pd.DataFrame, data_elements: dict[str, Any]) -> pd.DataFrame:
    return df[[column for column in data_elements if column in df.columns]]


def sample_value(element: dict[str, Any]) -> str:
    choices = element.get("choices") or []
    if choices:
        first_choice = choices[0]
        name = first_choice.get("name")
        if isinstance(name, dict):
            return str(name.get("en") or next(iter(name.values()), "synthetic"))
        if name:
            return str(name)
        if "value" in first_choice:
            return str(first_choice["value"])

    value_type = element.get("valueType") or element.get("datatype") or "xsd:string"
    if isinstance(value_type, list):
        value_type = value_type[0] if value_type else "xsd:string"
    value_type = str(value_type)
    if "integer" in value_type:
        return "0"
    if "decimal" in value_type or "float" in value_type or "double" in value_type:
        return "0.0"
    if "boolean" in value_type:
        return "false"
    if "dateTime" in value_type:
        return "2024-01-01T00:00:00Z"
    if "date" in value_type:
        return "2024-01-01"
    return "synthetic"


def fallback_rows(
    participant_ids: list[str],
    data_elements: dict[str, Any],
    count: int = 20,
) -> pd.DataFrame:
    ids = participant_ids[:count] or ["synthetic-participant-001"]
    rows: list[dict[str, Any]] = []
    for participant_id in ids:
        row = {column: "" for column in data_elements}
        row["participant_id"] = participant_id
        row["session_id"] = BASELINE_SESSION_ID
        for column, element in data_elements.items():
            if column in {"participant_id", "session_id"}:
                continue
            row[column] = sample_value(element)
        rows.append(row)
    return pd.DataFrame(rows)


def build_phenotype(
    repo: Path,
    output_dir: Path,
    redcap_csv: Path,
    max_rows: int | None,
) -> dict[str, Any]:
    reproschema_root = repo / "src" / "b2aiprep" / "redcap2rs"
    reorg_csv = repo / "src" / "b2aiprep" / "prepare" / "resources" / "bids_field_organization.csv"

    schemas = load_reproschema(reproschema_root)
    element_to_schema: dict[str, str] = {}
    for schema_name, payload in schemas.items():
        for element_name in payload["data_elements"]:
            element_to_schema[element_name] = schema_name

    df = pd.read_csv(redcap_csv, dtype=str, keep_default_na=True)
    if max_rows is not None:
        df = df.head(max_rows).copy()
    participant_ids = (
        df["record_id"].dropna().astype(str).drop_duplicates().head(50).tolist()
        if "record_id" in df.columns
        else []
    )

    checkboxes = checkbox_columns(list(df.columns))
    for base, option_columns in checkboxes.items():
        if base in element_to_schema:
            for option_column in option_columns:
                element_to_schema[option_column] = element_to_schema[base]

    reorg = pd.read_csv(reorg_csv, dtype=str, keep_default_na=False)
    reorg = reorg.loc[reorg["delete"].str.upper() != "YES"].copy()

    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Any] = {
        "tables": [],
        "missing_columns": [],
        "missing_metadata": [],
        "fallback_tables": [],
    }

    for table_name, group_df in reorg.groupby("schema_name", sort=True):
        group = group_df["group"].iloc[0]
        table_dir = output_dir / group if group else output_dir
        source_columns: list[str] = []
        output_columns: list[str] = []
        column_sources: list[tuple[str, str, bool]] = []
        data_elements: dict[str, dict[str, Any]] = {
            "participant_id": id_element("A unique identifier for the participant."),
            "session_id": id_element("A normalized identifier for the participant session."),
        }
        source_schema_urls: list[str] = []

        for _, mapping in group_df.iterrows():
            source_col = str(mapping["column_name_source"])
            output_col = str(mapping["column_name"])
            if source_col == "" or output_col == "":
                continue

            if source_col not in df.columns:
                if source_col in checkboxes:
                    continue
                written["missing_columns"].append(
                    {"table": table_name, "column_name_source": source_col}
                )
                source_present = False
            else:
                source_present = True

            schema_key = element_to_schema.get(source_col)
            column_choice = None
            column_base = source_col
            if schema_key is None and "___" in source_col:
                column_base, column_choice = source_col.rsplit("___", maxsplit=1)
                schema_key = element_to_schema.get(column_base)
            elif "___" in source_col:
                column_base, column_choice = source_col.rsplit("___", maxsplit=1)

            if schema_key is None or column_base not in schemas[schema_key]["data_elements"]:
                element = id_element(f"Synthetic metadata placeholder for {output_col}.")
                written["missing_metadata"].append(
                    {"table": table_name, "column_name_source": source_col}
                )
            else:
                element = deepcopy(schemas[schema_key]["data_elements"][column_base])
                source_schema_urls.append(schemas[schema_key].get("url"))
                if column_choice is not None and column_base in checkboxes:
                    choices = element.get("choices") or []
                    element["choices"] = [
                        choice for choice in choices
                        if str(choice.get("value")) == str(column_choice)
                    ]
                    element["valueType"] = "xsd:integer"
                    element["datatype"] = "xsd:integer"

            description = str(mapping.get("description") or "")
            if description:
                element["description"] = description
            elif not element.get("description"):
                question = element.get("question")
                if isinstance(question, dict):
                    element["description"] = question.get("en", "")
                else:
                    element["description"] = str(question or "")

            if source_present:
                source_columns.append(source_col)
            output_columns.append(output_col)
            column_sources.append((source_col, output_col, source_present))
            data_elements[output_col] = element

        if not column_sources:
            continue

        unique_source_columns = list(dict.fromkeys(source_columns))
        selected = df[["record_id", *unique_source_columns]].copy()
        rename_map = {
            "record_id": "participant_id",
            **{
                source_col: output_col
                for source_col, output_col, source_present in column_sources
                if source_present
            },
        }
        selected = selected.rename(columns=rename_map)

        duplicate_outputs = selected.columns[selected.columns.duplicated()].tolist()
        if duplicate_outputs:
            selected = selected.loc[:, ~selected.columns.duplicated()]

        missing_output_columns = [
            output_col
            for _, output_col, source_present in column_sources
            if not source_present and output_col not in selected.columns
        ]
        if missing_output_columns:
            selected = pd.concat(
                [
                    selected,
                    pd.DataFrame(
                        {column: pd.NA for column in missing_output_columns},
                        index=selected.index,
                    ),
                ],
                axis=1,
            )

        session_candidates = [
            column
            for column in selected.columns
            if column == "session_id" or column.endswith("_session_id") or column.endswith("session_id")
        ]
        if "session_id" in selected.columns:
            selected["session_id"] = selected["session_id"].fillna(BASELINE_SESSION_ID)
            selected.loc[selected["session_id"].astype(str) == "", "session_id"] = BASELINE_SESSION_ID
        else:
            selected.insert(
                1,
                "session_id",
                selected.apply(lambda row: first_non_empty(row, session_candidates), axis=1),
            )

        present_output_columns = [
            output_col
            for _, output_col, source_present in column_sources
            if source_present and output_col in selected.columns
        ]
        present_non_key_columns = [
            column for column in present_output_columns
            if column not in {"participant_id", "session_id"}
        ]
        fallback = False
        if present_non_key_columns:
            selected = selected.dropna(how="all", subset=present_non_key_columns)
            selected = selected.drop_duplicates()
        else:
            selected = pd.DataFrame()

        if selected.empty:
            selected = fallback_rows(participant_ids, data_elements)
            fallback = True

        data_elements = {
            key: value
            for key, value in data_elements.items()
            if key in selected.columns
        }
        selected = ordered_output(selected, data_elements)

        table_dir.mkdir(parents=True, exist_ok=True)
        table_tsv = table_dir / f"{table_name}.tsv"
        table_json = table_dir / f"{table_name}.json"
        selected.to_csv(table_tsv, sep="\t", index=False, na_rep="")

        first_url = next((url for url in source_schema_urls if url), None)
        payload = {
            table_name: {
                "description": (
                    "Synthetic phenotype table generated from public b2aiprep "
                    "synthetic data and bundled ReproSchema metadata."
                ),
                "url": first_url,
                "data_elements": data_elements,
            }
        }
        write_json(table_json, payload)
        written["tables"].append(
            {
                "table": table_name,
                "group": group,
                "rows": int(selected.shape[0]),
                "columns": int(selected.shape[1]),
                "tsv": str(table_tsv),
                "json": str(table_json),
            }
        )
        if fallback:
            written["fallback_tables"].append(table_name)

    return written


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="/tmp/b2aiprep", type=Path)
    parser.add_argument("--out", default="/tmp/b2ai-synth-out/phenotype", type=Path)
    parser.add_argument(
        "--redcap-csv",
        default="/tmp/b2aiprep/data/sdv_redcap_synthetic_data_1000_rows.csv",
        type=Path,
    )
    parser.add_argument(
        "--max-rows",
        default=None,
        type=int,
        help="Optional number of source CSV rows to use. Omit for all public synthetic rows.",
    )
    parser.add_argument("--summary", default="/tmp/b2ai-synth-out/build_summary.json", type=Path)
    args = parser.parse_args()

    if not args.repo.is_dir():
        raise SystemExit(f"Repo not found: {args.repo}")
    if not args.redcap_csv.is_file():
        raise SystemExit(f"Synthetic RedCap CSV not found: {args.redcap_csv}")

    if args.out.exists():
        for path in sorted(args.out.rglob("*"), reverse=True):
            if path.is_file() or path.is_symlink():
                path.unlink()
            elif path.is_dir():
                path.rmdir()

    summary = build_phenotype(
        repo=args.repo.resolve(),
        output_dir=args.out.resolve(),
        redcap_csv=args.redcap_csv.resolve(),
        max_rows=args.max_rows,
    )
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.summary, summary)
    print(f"Wrote {len(summary['tables'])} phenotype tables to {args.out}")
    print(f"Summary: {args.summary}")


if __name__ == "__main__":
    main()
