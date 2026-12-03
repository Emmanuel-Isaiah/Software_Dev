import { test } from "node:test";
import assert from "node:assert/strict";
import { parseCsv, toNumber, reconcile, resultsToCsv } from "../src/recon.js";

test("parseCsv handles quotes, embedded commas/newlines, CRLF and BOM", () => {
  const text = '﻿id,name,amount\r\n1,"Smith, J",10\r\n2,"say ""hi""\nthere",  5 \r\n';
  const { header, rows } = parseCsv(text);
  assert.deepEqual(header, ["id", "name", "amount"]);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].name, "Smith, J");
  assert.equal(rows[1].name, 'say "hi"\nthere');
  assert.equal(rows[1].amount, "5");
});

test("parseCsv rejects an unclosed quote", () => {
  assert.throws(() => parseCsv('a,b\n1,"oops\n'), /unclosed quote/);
});

test("toNumber understands accounting formats", () => {
  assert.equal(toNumber("1,234.50"), 1234.5);
  assert.equal(toNumber("(12.00)"), -12);
  assert.equal(toNumber("$5"), 5);
  assert.equal(toNumber(""), null);
  assert.equal(toNumber("abc"), null);
});

const source = parseCsv(
  "plant,month,qty,amount\nTOR,2026-10,10,100.10\nTOR,2026-10,5,50.20\nMTL,2026-10,7,70\nHFX,2026-10,1,9.99\n",
).rows;
const report = parseCsv(
  "Plant,Month,qty,amount\nTOR,2026-10,15,150.30\nMTL,2026-10,7,71\nWPG,2026-10,2,20\n",
).rows.map((r) => ({ plant: r.Plant, month: r.Month, qty: r.qty, amount: r.amount }));

test("reconcile groups, totals and classifies keys", () => {
  const out = reconcile(source, report, { keys: ["plant", "month"], measures: ["qty", "amount"] });
  const by = Object.fromEntries(out.results.map((r) => [r.key, r]));
  assert.equal(by["TOR | 2026-10"].status, "match"); // 100.10 + 50.20 = 150.30 exactly, no float drift
  assert.equal(by["MTL | 2026-10"].status, "mismatch");
  assert.equal(by["MTL | 2026-10"].diffs.amount, 1);
  assert.equal(by["HFX | 2026-10"].status, "missing_in_report");
  assert.equal(by["WPG | 2026-10"].status, "missing_in_source");
  assert.deepEqual(
    { m: out.summary.match, mm: out.summary.mismatch, r: out.summary.missing_in_report, s: out.summary.missing_in_source },
    { m: 1, mm: 1, r: 1, s: 1 },
  );
  assert.equal(out.summary.grand.amount.diff, 11.01); // 241.30 - 230.29, exact
});

test("tolerance absorbs small rounding differences", () => {
  const out = reconcile(source, report, { keys: ["plant"], measures: ["amount"], tolerance: 1 });
  assert.equal(out.results.find((r) => r.key === "MTL").status, "match");
});

test("keys are trimmed and case-insensitive", () => {
  const out = reconcile([{ k: " abc ", v: "1" }], [{ k: "ABC", v: "1" }], { keys: ["k"], measures: ["v"] });
  assert.equal(out.results[0].status, "match");
});

test("non-numeric measures are reported, not silently zeroed", () => {
  const out = reconcile([{ k: "a", v: "n/a" }], [{ k: "a", v: "0" }], { keys: ["k"], measures: ["v"] });
  assert.deepEqual(out.problems.source, [{ line: 2, column: "v", value: "n/a" }]);
});

test("resultsToCsv escapes values", () => {
  const out = reconcile([{ k: 'a,"b"', v: "1" }], [], { keys: ["k"], measures: ["v"] });
  const csv = resultsToCsv(out.results, ["v"]);
  assert.match(csv, /^key,status,v_source,v_report,v_diff\n"A,""B""",missing_in_report,1,,$/);
});

test("reconcile requires keys and measures", () => {
  assert.throws(() => reconcile([], [], { keys: [], measures: ["x"] }), /key/);
  assert.throws(() => reconcile([], [], { keys: ["x"], measures: [] }), /measure/);
});
