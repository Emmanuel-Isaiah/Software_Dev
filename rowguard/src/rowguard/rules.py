"""Rule implementations.

Each rule is a small class with a ``check`` method that receives the parsed
rows (a list of dicts) and returns a list of ``Violation`` objects. Rules are
registered by name so they can be referenced from a YAML rules file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

Row = dict[str, str]


@dataclass(frozen=True)
class Violation:
    rule: str
    column: str | None
    message: str
    row_numbers: tuple[int, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "column": self.column,
            "message": self.message,
            "row_numbers": list(self.row_numbers),
        }


class RuleConfigError(ValueError):
    """Raised when a rule in the rules file is missing options or misnamed."""


RULES: dict[str, type["Rule"]] = {}

# Data rows start on line 2 of the file (line 1 is the header). Reporting file
# line numbers makes it easy to jump straight to the bad record in an editor.
FIRST_DATA_LINE = 2
MAX_ROWS_REPORTED = 20


def register(name: str) -> Callable[[type["Rule"]], type["Rule"]]:
    def deco(cls: type["Rule"]) -> type["Rule"]:
        cls.name = name
        RULES[name] = cls
        return cls

    return deco


def _to_decimal(value: str) -> Decimal | None:
    try:
        return Decimal(value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None


def _line_numbers(indexes: Iterable[int]) -> tuple[int, ...]:
    return tuple(i + FIRST_DATA_LINE for i in indexes)


class Rule:
    name = "rule"
    needs_column = True

    def __init__(self, column: str | None = None, **options: Any) -> None:
        if self.needs_column and not column:
            raise RuleConfigError(f"rule '{self.name}' needs a 'column'")
        self.column = column
        self.options = options

    def option(self, key: str, default: Any = ...) -> Any:
        if key in self.options:
            return self.options[key]
        if default is ...:
            raise RuleConfigError(f"rule '{self.name}' needs option '{key}'")
        return default

    def check(self, rows: list[Row]) -> list[Violation]:  # pragma: no cover
        raise NotImplementedError

    # helpers -------------------------------------------------------------
    def _fail_rows(self, bad: list[int], message: str) -> list[Violation]:
        if not bad:
            return []
        shown = bad[:MAX_ROWS_REPORTED]
        more = f" (showing first {MAX_ROWS_REPORTED})" if len(bad) > MAX_ROWS_REPORTED else ""
        return [
            Violation(
                rule=self.name,
                column=self.column,
                message=f"{len(bad)} row(s) {message}{more}",
                row_numbers=_line_numbers(shown),
            )
        ]


@register("not_null")
class NotNull(Rule):
    def check(self, rows: list[Row]) -> list[Violation]:
        bad = [i for i, r in enumerate(rows) if (r.get(self.column) or "").strip() == ""]
        return self._fail_rows(bad, "are empty")


@register("unique")
class Unique(Rule):
    def check(self, rows: list[Row]) -> list[Violation]:
        seen: dict[str, int] = {}
        bad: list[int] = []
        for i, r in enumerate(rows):
            value = (r.get(self.column) or "").strip()
            if value == "":
                continue  # emptiness is not_null's job
            if value in seen:
                bad.append(i)
            else:
                seen[value] = i
        return self._fail_rows(bad, "repeat a value seen earlier")


@register("in_set")
class InSet(Rule):
    def check(self, rows: list[Row]) -> list[Violation]:
        allowed = {str(v) for v in self.option("values")}
        bad = [
            i
            for i, r in enumerate(rows)
            if (r.get(self.column) or "").strip() not in allowed
            and (r.get(self.column) or "").strip() != ""
        ]
        return self._fail_rows(bad, f"are not one of {sorted(allowed)}")


@register("range")
class Range(Rule):
    def check(self, rows: list[Row]) -> list[Violation]:
        lo = self.options.get("min")
        hi = self.options.get("max")
        if lo is None and hi is None:
            raise RuleConfigError("rule 'range' needs 'min' and/or 'max'")
        lo_d = Decimal(str(lo)) if lo is not None else None
        hi_d = Decimal(str(hi)) if hi is not None else None
        bad = []
        for i, r in enumerate(rows):
            raw = (r.get(self.column) or "").strip()
            if raw == "":
                continue
            value = _to_decimal(raw)
            if value is None or (lo_d is not None and value < lo_d) or (hi_d is not None and value > hi_d):
                bad.append(i)
        bounds = " and ".join(
            part for part in (f">= {lo}" if lo is not None else "", f"<= {hi}" if hi is not None else "") if part
        )
        return self._fail_rows(bad, f"are not numeric or not {bounds}")


@register("regex")
class Regex(Rule):
    def check(self, rows: list[Row]) -> list[Violation]:
        pattern = re.compile(self.option("pattern"))
        bad = [
            i
            for i, r in enumerate(rows)
            if (r.get(self.column) or "").strip() != ""
            and not pattern.fullmatch((r.get(self.column) or "").strip())
        ]
        return self._fail_rows(bad, f"do not match /{pattern.pattern}/")


@register("row_count")
class RowCount(Rule):
    needs_column = False

    def check(self, rows: list[Row]) -> list[Violation]:
        lo = self.options.get("min")
        hi = self.options.get("max")
        n = len(rows)
        if (lo is not None and n < lo) or (hi is not None and n > hi):
            return [Violation(self.name, None, f"file has {n} rows, expected between {lo} and {hi}")]
        return []


@register("sum_equals")
class SumEquals(Rule):
    """Reconcile a column total against a control total from the source system.

    ``tolerance`` absorbs rounding differences (e.g. 0.01 for currency).
    """

    def check(self, rows: list[Row]) -> list[Violation]:
        expected = Decimal(str(self.option("expected")))
        tolerance = Decimal(str(self.option("tolerance", 0)))
        total = Decimal(0)
        unparsable: list[int] = []
        for i, r in enumerate(rows):
            raw = (r.get(self.column) or "").strip()
            if raw == "":
                continue
            value = _to_decimal(raw)
            if value is None:
                unparsable.append(i)
            else:
                total += value
        out = self._fail_rows(unparsable, "could not be parsed as numbers")
        if abs(total - expected) > tolerance:
            out.append(
                Violation(
                    self.name,
                    self.column,
                    f"column total {total} differs from control total {expected} "
                    f"by {total - expected} (tolerance {tolerance})",
                )
            )
        return out


def build_rule(spec: dict[str, Any]) -> Rule:
    spec = dict(spec)
    name = spec.pop("rule", None)
    if name not in RULES:
        raise RuleConfigError(f"unknown rule '{name}'. Known rules: {', '.join(sorted(RULES))}")
    return RULES[name](**spec)
