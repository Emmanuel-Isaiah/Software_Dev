"""Load a CSV and a rules file, run every rule, and collect a report."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .rules import Rule, RuleConfigError, Violation, build_rule


@dataclass
class Report:
    source: str
    row_count: int
    rules_run: int
    violations: list[Violation] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.violations

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "row_count": self.row_count,
            "rules_run": self.rules_run,
            "passed": self.passed,
            "violations": [v.to_dict() for v in self.violations],
        }


def read_csv(text: str) -> tuple[list[str], list[dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    return list(reader.fieldnames or []), rows


def load_rules(text: str) -> list[Rule]:
    data = yaml.safe_load(text) or {}
    specs = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(specs, list):
        raise RuleConfigError("rules file must contain a top-level 'rules:' list")
    return [build_rule(s) for s in specs]


def validate(csv_text: str, rules: list[Rule], source: str = "<memory>") -> Report:
    header, rows = read_csv(csv_text)
    violations: list[Violation] = []

    # A rule that points at a column that is not in the file is almost always
    # a typo or an upstream schema change, so surface it instead of silently
    # treating every value as empty.
    for rule in rules:
        if rule.column and rule.column not in header:
            violations.append(
                Violation(rule.name, rule.column, f"column '{rule.column}' is not in the file header")
            )
            continue
        violations.extend(rule.check(rows))

    return Report(source=source, row_count=len(rows), rules_run=len(rules), violations=violations)


def validate_files(csv_path: str | Path, rules_path: str | Path) -> Report:
    csv_text = Path(csv_path).read_text(encoding="utf-8-sig")
    rules = load_rules(Path(rules_path).read_text(encoding="utf-8"))
    return validate(csv_text, rules, source=str(csv_path))
