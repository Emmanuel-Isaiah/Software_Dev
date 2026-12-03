# rowguard

[![ci](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml)

Declarative validation for CSV extracts, so bad data is caught **before** it reaches a dashboard or a report.

You describe what "good" looks like in a small YAML file, and `rowguard` checks every row, reports the exact file
line numbers that break each rule, and exits non-zero so it can gate a CI job, a cron task or an Airflow step.

I built it because the same handful of checks (no blank keys, no duplicates, valid codes, totals that reconcile
with the source system) kept coming up when I validated ERP and pipeline loads by hand.

## Install

```bash
pip install -e ".[dev]"     # from a clone; Python 3.10+
```

## Usage

```bash
rowguard validate examples/orders.csv --rules examples/orders.rules.yaml
rowguard validate examples/orders.csv -r examples/orders.rules.yaml --format json   # machine-readable
rowguard rules                                                                     # list rule types
```

```
FAIL  examples/orders.csv  (5 rows, 8 rules)
  - unique: [order_id] 1 row(s) repeat a value seen earlier
      lines: 5
  - not_null: [qty] 1 row(s) are empty
      lines: 4
  - range: [qty] 1 row(s) are not numeric or not >= 0
      lines: 6
```

Exit codes: `0` all rules passed, `1` violations found, `2` bad input or rules file.

## Rules file

```yaml
rules:
  - { rule: row_count, min: 1 }
  - { rule: not_null,  column: order_id }
  - { rule: unique,    column: order_id }
  - { rule: in_set,    column: plant, values: [TOR, MTL, HFX] }
  - { rule: range,     column: qty, min: 0 }
  - { rule: regex,     column: email, pattern: '[^@\s]+@[^@\s]+\.\w+' }
  - { rule: sum_equals, column: amount, expected: 515.50, tolerance: 0.01 }   # control total
```

| Rule | Options | Notes |
|---|---|---|
| `not_null` | `column` | Whitespace-only counts as empty. |
| `unique` | `column` | Flags the 2nd and later occurrences. Empty values are left to `not_null`. |
| `in_set` | `column`, `values` | |
| `range` | `column`, `min` and/or `max` | Accepts `1,000.50`. Non-numeric values fail. |
| `regex` | `column`, `pattern` | Full match. |
| `row_count` | `min` and/or `max` | |
| `sum_equals` | `column`, `expected`, `tolerance` | Reconciles a column total with a source-system control total, using `Decimal` to avoid float drift. |

A rule that names a column missing from the header is reported as a violation rather than silently passing,
because that almost always means an upstream schema change.

## Use as a library

```python
from rowguard import load_rules, validate

report = validate(open("orders.csv").read(), load_rules(open("rules.yaml").read()))
if not report.passed:
    raise SystemExit(report.to_dict())
```

## Design notes

- Rules are small classes registered by name (`@register("unique")`), so adding a rule is one class plus a test.
- Line numbers are file line numbers (header = line 1) so you can jump straight to the record.
- Money is summed with `Decimal`, not `float`.
- Only dependency is PyYAML.

## Development

```bash
pytest -q
```

CI runs the tests on Python 3.10, 3.12 and 3.13 (see `.github/workflows/ci.yml` at the repo root).

## Ideas / roadmap

- Parquet input via `pyarrow`
- Cross-file rules (foreign keys between two extracts)
- A GitHub Action wrapper

MIT licensed.
