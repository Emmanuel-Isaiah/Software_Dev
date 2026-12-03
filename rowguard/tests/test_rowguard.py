import json
from pathlib import Path

import pytest

from rowguard import RuleConfigError, load_rules, validate
from rowguard.cli import main

CSV = """order_id,status,qty,amount,email
A1,shipped,3,10.50,a@x.com
A2,pending,0,4.25,b@x.com
A2,lost,-1,,not-an-email
A4,,5,"1,000.00",d@x.com
"""


def run(rules_yaml: str, csv: str = CSV):
    return validate(csv, load_rules(rules_yaml))


def test_not_null_reports_file_line_numbers():
    report = run("rules:\n  - {rule: not_null, column: status}")
    assert not report.passed
    (v,) = report.violations
    assert v.row_numbers == (5,)  # header is line 1


def test_unique_flags_second_occurrence_only():
    (v,) = run("rules:\n  - {rule: unique, column: order_id}").violations
    assert v.row_numbers == (4,)


def test_in_set_ignores_empty_values():
    (v,) = run("rules:\n  - {rule: in_set, column: status, values: [shipped, pending]}").violations
    assert v.row_numbers == (4,)


def test_range_handles_thousand_separators_and_non_numeric():
    report = run("rules:\n  - {rule: range, column: amount, min: 0, max: 500}")
    (v,) = report.violations
    assert v.row_numbers == (5,)  # 1,000.00 > 500; the empty value is skipped


def test_regex_full_match():
    (v,) = run(r"rules:" "\n" r"  - {rule: regex, column: email, pattern: '[^@\s]+@[^@\s]+\.\w+'}").violations
    assert v.row_numbers == (4,)


def test_sum_equals_with_tolerance():
    assert run("rules:\n  - {rule: sum_equals, column: amount, expected: 1014.75}").passed
    assert run("rules:\n  - {rule: sum_equals, column: amount, expected: 1014.70, tolerance: 0.05}").passed
    report = run("rules:\n  - {rule: sum_equals, column: amount, expected: 1000}")
    assert "differs from control total" in report.violations[0].message


def test_row_count():
    assert run("rules:\n  - {rule: row_count, min: 1, max: 10}").passed
    assert not run("rules:\n  - {rule: row_count, min: 5}").passed


def test_missing_column_is_a_violation_not_a_crash():
    (v,) = run("rules:\n  - {rule: not_null, column: customer}").violations
    assert "not in the file header" in v.message


@pytest.mark.parametrize(
    "bad",
    [
        "rules:\n  - {rule: nope, column: a}",
        "rules:\n  - {rule: not_null}",
        "rules:\n  - {rule: in_set, column: status}",
        "not_rules: []",
    ],
)
def test_bad_config_raises(bad):
    with pytest.raises(RuleConfigError):
        r = load_rules(bad)
        validate(CSV, r)


def test_cli_exit_codes_and_json(tmp_path: Path, capsys):
    data = tmp_path / "d.csv"
    data.write_text(CSV)
    good = tmp_path / "good.yaml"
    good.write_text("rules:\n  - {rule: not_null, column: order_id}\n")
    bad = tmp_path / "bad.yaml"
    bad.write_text("rules:\n  - {rule: unique, column: order_id}\n")

    assert main(["validate", str(data), "-r", str(good)]) == 0
    assert main(["validate", str(data), "-r", str(bad), "-f", "json"]) == 1
    out = capsys.readouterr().out
    payload = json.loads(out[out.index("{"):])
    assert payload["passed"] is False
    assert main(["validate", str(tmp_path / "missing.csv"), "-r", str(good)]) == 2
