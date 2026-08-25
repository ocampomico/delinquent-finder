"""
LA County Delinquent Property Tax Lead Finder
----------------------------------------------
Pulls LA County's public tax-defaulted property records (the Secured Defaulted
Tax Roll ArcGIS layer), enriches each parcel with its situs address from the
parcel roll, and writes a normalized CSV of leads.

Configured via config.yaml (source endpoint, filters, enrichment).

Usage:
    python scraper.py --source la_county
    python scraper.py --source la_county --output-dir ./leads
"""

import argparse
import socket
import sys
import time
from pathlib import Path

import pandas as pd
import requests
import yaml

# Some hosts (e.g. services.arcgis.com via Azure Front Door) advertise an IPv6
# address, but many machines/networks have no working IPv6 route. requests can
# then pick IPv6 first and fail with "No route to host" / ConnectionError.
# Force IPv4-only resolution to avoid this.
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_only_getaddrinfo(host, port, family=0, *args, **kwargs):
    return _orig_getaddrinfo(host, port, socket.AF_INET, *args, **kwargs)


socket.getaddrinfo = _ipv4_only_getaddrinfo

# The schema every lead row gets normalized into.
STANDARD_COLUMNS = [
    "property_address",
    "parcel_id",
    "amount_owed",
    "years_delinquent",
    "county",
    "state",
    "source",
]


def load_config(path="config.yaml"):
    with open(path, "r") as f:
        return yaml.safe_load(f)


def normalize(df, column_map, county, state, source_name, amount_fields=None):
    """Rename source-specific columns to the standard schema and fill gaps.

    amount_fields: optional list of RAW source columns to sum into amount_owed
    (used when a source has no single total field, e.g. Tax+Penalty+Cost).
    """
    if amount_fields:
        total = sum(
            pd.to_numeric(df.get(col), errors="coerce").fillna(0)
            for col in amount_fields
        )
        df = df.copy()
        df["amount_owed"] = total
    df = df.rename(columns=column_map)
    for col in STANDARD_COLUMNS:
        if col not in df.columns:
            df[col] = None
    df["county"] = county
    df["state"] = state
    df["source"] = source_name
    return df[STANDARD_COLUMNS]


def _get_with_retries(endpoint, params, timeout=60, retries=4, backoff=2.0):
    """GET with retry+exponential backoff for flaky/slow servers."""
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.get(endpoint, params=params, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.exceptions.RequestException as e:
            last_err = e
            wait = backoff * (2 ** attempt)
            print(f"  [retry] request failed ({e.__class__.__name__}); "
                  f"retry {attempt + 1}/{retries} in {wait:.0f}s ...")
            time.sleep(wait)
    raise last_err


def _ain_key(v):
    """Normalize a parcel id to a string key for joining (drop trailing .0)."""
    s = str(v).strip()
    return s[:-2] if s.endswith(".0") else s


def fetch_arcgis_lookup(endpoint, key_field, values, out_fields, chunk_size=100):
    """
    Build a {key_value: attributes} lookup from an ArcGIS layer, querying in
    chunked `key_field IN (...)` batches to enrich another dataset by join key.
    """
    uniq = sorted({_ain_key(v) for v in values if v not in (None, "")})
    lookup = {}
    out_param = ",".join([key_field] + list(out_fields))
    for i in range(0, len(uniq), chunk_size):
        chunk = uniq[i:i + chunk_size]
        in_list = ",".join("'" + v.replace("'", "''") + "'" for v in chunk)
        params = {
            "where": f"{key_field} IN ({in_list})",
            "outFields": out_param,
            "f": "json",
        }
        data = _get_with_retries(endpoint, params).json()
        if "error" in data:
            raise RuntimeError(f"ArcGIS lookup error: {data['error']}")
        for feat in data.get("features", []):
            a = feat["attributes"]
            lookup[_ain_key(a.get(key_field))] = a
        print(f"  [enrich] looked up {min(i + chunk_size, len(uniq)):,}/{len(uniq):,} parcels ...")
        time.sleep(0.2)
    return lookup


def fetch_arcgis_rest(endpoint, page_size=1000, where="1=1", max_records=None):
    """
    Paginate an ArcGIS FeatureServer/MapServer query endpoint.
    Most CA county open-data portals (built on ArcGIS Hub) expose data this way.
    The endpoint should end in something like '/FeatureServer/0/query'.

    where        -> server-side SQL filter to cut down huge tables
    max_records  -> stop after roughly this many records (None = pull all)
    """
    # Ask the server how big this query is, so we can show progress.
    total = None
    try:
        count_resp = _get_with_retries(
            endpoint,
            {"where": where, "returnCountOnly": "true", "f": "json"},
        )
        total = count_resp.json().get("count")
    except Exception:
        pass  # progress is best-effort; pagination still works without it

    if max_records is not None and total is not None:
        total = min(total, max_records)
    if total is not None:
        print(f"  [arcgis] {total:,} records to fetch (where: {where})")

    all_records = []
    offset = 0
    while True:
        params = {
            "where": where,
            "outFields": "*",
            "f": "json",
            "resultOffset": offset,
            "resultRecordCount": page_size,
        }
        resp = _get_with_retries(endpoint, params)
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"ArcGIS API error: {data['error']}")
        features = data.get("features", [])
        if not features:
            break
        all_records.extend(feat["attributes"] for feat in features)

        pct = f" ({len(all_records) / total:.0%})" if total else ""
        print(f"  [arcgis] {len(all_records):,} records{pct} ...")

        if max_records is not None and len(all_records) >= max_records:
            all_records = all_records[:max_records]
            break
        if len(features) < page_size:
            break
        offset += page_size
        time.sleep(0.2)  # be polite to the server
    return pd.DataFrame(all_records)


ADAPTERS = {
    "arcgis_rest": fetch_arcgis_rest,
}


def run_source(source_cfg, output_dir="."):
    name = source_cfg["name"]
    adapter_type = source_cfg["type"]
    endpoint = source_cfg["endpoint"]

    if "REPLACE_WITH" in str(endpoint):
        print(f"[skip] {name}: endpoint not configured yet (see config.yaml)")
        return

    fetch_fn = ADAPTERS.get(adapter_type)
    if not fetch_fn:
        print(f"[skip] {name}: unknown adapter type '{adapter_type}'")
        return

    print(f"[fetch] {name} via {adapter_type} ...")
    fetch_kwargs = {}
    if adapter_type == "arcgis_rest":
        if "where" in source_cfg:
            fetch_kwargs["where"] = source_cfg["where"]
        if "max_records" in source_cfg:
            fetch_kwargs["max_records"] = source_cfg["max_records"]
    try:
        raw_df = fetch_fn(endpoint, **fetch_kwargs)
    except Exception as e:
        print(f"[error] {name}: {e}")
        return

    print(f"[ok] {name}: pulled {len(raw_df)} raw records")

    df = normalize(
        raw_df,
        column_map=source_cfg.get("column_map", {}),
        county=source_cfg.get("county", ""),
        state=source_cfg.get("state", ""),
        source_name=name,
        amount_fields=source_cfg.get("amount_fields"),
    )

    # Drop rows with no owed amount or a zero/blank balance (already paid off)
    if "amount_owed" in df.columns:
        df["amount_owed"] = pd.to_numeric(df["amount_owed"], errors="coerce").round(2)
        df = df[df["amount_owed"].fillna(0) > 0]

    # Optional: enrich rows by joining a second ArcGIS layer on a shared key
    # (e.g. attach property_address from the parcel roll, keyed by AIN).
    enrich_cfg = source_cfg.get("enrich")
    if enrich_cfg and len(df):
        join_local = enrich_cfg.get("join_local", "parcel_id")
        key_field = enrich_cfg["join_remote"]
        field_map = enrich_cfg["field_map"]  # {remote_field: standard_col}
        values = df[join_local].dropna().unique()
        print(f"[enrich] {name}: looking up {len(values):,} parcels in second layer ...")
        try:
            lookup = fetch_arcgis_lookup(
                enrich_cfg["endpoint"], key_field, values, list(field_map.keys())
            )
            for remote_f, std_col in field_map.items():
                df[std_col] = df[join_local].map(
                    lambda v: (lookup.get(_ain_key(v)) or {}).get(remote_f)
                )
            first_col = next(iter(field_map.values()))
            matched = df[first_col].notna().sum()
            print(f"[enrich] {name}: matched {matched:,}/{len(df):,} rows")
        except Exception as e:
            print(f"[enrich] {name}: enrichment failed ({e}); writing un-enriched data")

    # Optional: collapse to one row per key (e.g. parcel), summing amount_owed
    # across that key's rows (a parcel can have multiple assessment-year rows).
    dedupe_on = source_cfg.get("dedupe_on")
    if dedupe_on and dedupe_on in df.columns and len(df):
        agg = {c: "first" for c in df.columns if c != dedupe_on}
        if "amount_owed" in agg:
            agg["amount_owed"] = "sum"
        if "years_delinquent" in agg:
            agg["years_delinquent"] = "max"
        before = len(df)
        df = df.groupby(dedupe_on, as_index=False, dropna=False).agg(agg)
        if "amount_owed" in df.columns:
            df["amount_owed"] = df["amount_owed"].round(2)
        print(f"[dedupe] {name}: {before:,} -> {len(df):,} rows by {dedupe_on}")

    # Optional: drop rows missing required fields (e.g. no property address).
    for col in source_cfg.get("require_fields", []):
        if col in df.columns:
            before = len(df)
            df = df[df[col].notna() & (df[col].astype(str).str.strip() != "")]
            print(f"[filter] {name}: dropped {before - len(df):,} rows missing {col}")

    out_path = Path(output_dir) / f"leads_{name}.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"[saved] {out_path} ({len(df)} rows)")


def main():
    parser = argparse.ArgumentParser(description="Pull delinquent property tax leads.")
    parser.add_argument("--source", help="Name of a single source in config.yaml to run")
    parser.add_argument("--all", action="store_true", help="Run every source in config.yaml")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--output-dir", default=".")
    args = parser.parse_args()

    config = load_config(args.config)
    sources = config.get("sources", [])

    if args.source:
        matches = [s for s in sources if s["name"] == args.source]
        if not matches:
            print(f"No source named '{args.source}' in {args.config}.")
            print("Available sources:", ", ".join(s["name"] for s in sources))
            sys.exit(1)
        for s in matches:
            run_source(s, args.output_dir)
    elif args.all:
        for s in sources:
            run_source(s, args.output_dir)
    else:
        print("Specify --source <name> or --all. Available sources:")
        for s in sources:
            print(f"  - {s['name']} ({s.get('county','?')}, {s.get('state','?')})")


if __name__ == "__main__":
    main()
