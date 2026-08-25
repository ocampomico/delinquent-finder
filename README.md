# delinquent-finder

Pulls tax-defaulted property leads from public county data sources and writes them to CSV.

Currently ships one source: **LA County** (`la_county`), backed by the LA County Treasurer & Tax Collector's public ArcGIS "Secured Defaulted Tax Roll" layer, enriched with situs addresses from the 2022 parcel roll.

## Output schema

| column | meaning |
|---|---|
| `property_address` | physical (situs) address of the parcel |
| `parcel_id` | assessor identification number (AIN) |
| `amount_owed` | sum of tax, penalty, and cost due |
| `years_delinquent` | count of years the parcel has been in default |

One row per parcel; amounts are summed across the parcel's assessment-year rows.

## Usage

### macOS / Linux

```sh
./run.sh --source la_county
```

`run.sh` creates a virtualenv, installs dependencies, and runs the scraper. Mac users can also double-click `scraper-mac.command`.

### Windows

Double-click `scraper-windows.bat`.

### Direct

```sh
pip install -r requirements.txt
python scraper.py --source la_county --output-dir ./leads
```

Results land in `leads/leads_la_county.csv`.

## Configuration

Sources are defined in `config.yaml`. Each entry maps a source's raw ArcGIS field names to the output schema and controls filtering, enrichment, and deduplication:

- `where` — server-side SQL filter (LA County's table is ~1.5M hierarchical rows; this narrows to `Record_Type = '02'`, the assessment-detail rows carrying the AIN and tax amounts)
- `max_records` — caps the pull; remove for a full run
- `column_map` / `amount_fields` — translate raw fields into the output schema
- `enrich` — joins a second layer (the parcel roll) on AIN to attach addresses
- `dedupe_on` / `require_fields` — one row per parcel, dropping leads with no usable address

## Data notes

LA County open data does **not** publish owner name or mailing address. Those require a licensed assessor roll or a skip-trace vendor keyed by AIN or address.

Scraper output is gitignored — lead CSVs stay local.
