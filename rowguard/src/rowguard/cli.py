"""Command line entry point: ``rowguard validate data.csv --rules rules.yaml``.

Exit codes: 0 = all rules passed, 1 = violations found, 2 = bad input/config.
Non-zero exits let the tool gate a CI job or an Airflow task.
"""

from __future__ import annotations

import argparse
import json
import sys

from .core import Report, validate_files
from .rules import RULES, RuleConfigError


def format_text(report: Report) -> str:
    status = "PASS" if report.passed else "FAIL"
    lines = [f"{status}  {report.source}  ({report.row_count} rows, {report.rules_run} rules)"]
    for v in report.violations:
        where = f"[{v.column}] " if v.column else ""
        lines.append(f"  - {v.rule}: {where}{v.message}")
        if v.row_numbers:
            lines.append(f"      lines: {', '.join(map(str, v.row_numbers))}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rowguard", description="Validate CSV files against YAML rules.")
    sub = parser.add_subparsers(dest="command", required=True)

    v = sub.add_parser("validate", help="validate a CSV file")
    v.add_argument("csv", help="path to the CSV file")
    v.add_argument("--rules", "-r", required=True, help="path to the YAML rules file")
    v.add_argument("--format", "-f", choices=["text", "json"], default="text")

    sub.add_parser("rules", help="list available rule types")

    args = parser.parse_args(argv)

    if args.command == "rules":
        print("\n".join(sorted(RULES)))
        return 0

    try:
        report = validate_files(args.csv, args.rules)
    except (OSError, RuleConfigError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report.to_dict(), indent=2) if args.format == "json" else format_text(report))
    return 0 if report.passed else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
