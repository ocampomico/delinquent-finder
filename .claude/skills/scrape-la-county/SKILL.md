---
name: scrape-la-county
description: Run the LA County tax-defaulted property lead scraper and report the results. Use when the user asks to run the scraper, pull/refresh LA County tax-defaulted leads, generate the leads CSV, or invokes /scrape-la-county. Triggers on "run the scraper", "get LA leads", "refresh leads", "pull tax-defaulted properties".
---

# Run the LA County Lead Scraper

Runs the tax-defaulted property scraper in this project and reports what it produced.

## Steps

1. **Run it.** From the project root, run the scraper directly with the project's
   Python (the venv already exists after the first setup):

   ```bash
   ./run.sh --source la_county
   ```

   `run.sh` handles the virtualenv, installs prerequisites, and (on a fresh
   machine) auto-installs Python. If `run.sh` is unavailable (e.g. on Windows),
   fall back to:

   ```bash
   .venv/bin/python scraper.py --source la_county
   ```

2. **Watch for the outcome lines.** A successful run ends with:
   - `[saved] leads_la_county.csv (<N> rows)`
   It also prints `[enrich]`, `[dedupe]`, and `[filter]` progress along the way.

3. **Report back to the user**, concisely:
   - How many leads were written and the output path (`leads_la_county.csv`).
   - A 2-3 row preview (parcel_id, amount_owed, property_address).
   - Note any `[error]`, `[retry]`, or `[skip]` lines if they appeared.

## Options the user may ask for

- **More/all records:** the run is capped by `max_records` in `config.yaml`
  (default 5000). To pull everything (~1.5M source rows → fewer final leads),
  remove or raise that value. Warn that a full pull is slow.
- **Different output folder:** add `--output-dir <path>` to the command.

## Good to know (answer if asked)

- Output columns: `parcel_id, property_address, amount_owed, years_delinquent,
  county, state, source`.
- `amount_owed` = Tax_Due + Penalty_Due + Cost_Due, summed per parcel.
- LA County open data has **no owner name or mailing address** — only the
  property (situs) address. Owner/mailing needs a licensed roll or a
  skip-trace vendor keyed by AIN/address.
