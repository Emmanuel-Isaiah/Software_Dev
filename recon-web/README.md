# Recon

[![ci](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml)

**Live demo:** https://emmanuel-isaiah.github.io/Software_Dev/recon-web/

A browser app that checks whether a report ties back to its source data. Load the source extract (say, an ERP
export) and the report output (the figures in a dashboard), pick the key columns and the amounts to compare,
and Recon shows every group that **matches**, **differs**, or is **missing** on one side, plus grand totals.

Files are processed entirely in the browser tab. Nothing is uploaded, so it is safe to use with financial data.

![Recon screenshot](docs/screenshot.png)

## Why

Before releasing a report I reconcile every figure with the source system. Doing that in Excel with lookups is
slow and error-prone when the report is aggregated differently from the extract. Recon aggregates both sides to
the same grain and diffs them.

## How it works

- `src/recon.js` holds all the logic and has no DOM dependency:
  - an RFC 4180 CSV parser (quoted fields, embedded commas and newlines, CRLF, Excel BOM)
  - number parsing for accounting formats (`1,234.50`, `(12.00)`, `$5`)
  - grouping and totalling in **integer cents**, so `100.10 + 50.20` equals `150.30` exactly and float drift never
    creates a false mismatch
  - keys are trimmed and case-insensitive; non-numeric amounts are reported by line instead of being counted as 0
- `src/app.js` wires the UI: column pickers (numeric columns are pre-selected as measures), tolerance, status
  filter, CSV export of the results.
- No framework and no build step. Plain ES modules.

## Run locally

```bash
npm test          # unit tests with Node's built-in test runner (Node 18+)
npm start         # serves the folder; or: python3 -m http.server
```

## Deploy

The app is plain static files, served by GitHub Pages straight from the `main` branch of
[Software_Dev](https://github.com/Emmanuel-Isaiah/Software_Dev). Tests run in the repo's CI workflow.

## Possible next steps

- Web Worker for files over ~50 MB
- Per-measure tolerances and percentage tolerance
- Drill-down from a mismatched group to the underlying rows

MIT licensed.
