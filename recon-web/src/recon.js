// Core logic for Recon: CSV parsing and source-vs-report reconciliation.
// No DOM access here, so it runs the same in the browser and in Node tests.

/**
 * Parse CSV text (RFC 4180 style): quoted fields, escaped quotes (""),
 * commas and newlines inside quotes, CRLF or LF line endings.
 * Returns { header: string[], rows: object[] }.
 */
export function parseCsv(text) {
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1); // strip BOM (Excel exports)
  const records = [];
  let field = "";
  let record = [];
  let inQuotes = false;

  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += c;
      }
    } else if (c === '"') {
      inQuotes = true;
    } else if (c === ",") {
      record.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      record.push(field);
      records.push(record);
      record = [];
      field = "";
    } else {
      field += c;
    }
  }
  if (inQuotes) throw new Error("CSV has an unclosed quote");
  if (field !== "" || record.length) {
    record.push(field);
    records.push(record);
  }

  const nonEmpty = records.filter((r) => !(r.length === 1 && r[0].trim() === ""));
  if (!nonEmpty.length) return { header: [], rows: [] };
  const header = nonEmpty[0].map((h) => h.trim());
  const rows = nonEmpty.slice(1).map((r) => Object.fromEntries(header.map((h, j) => [h, (r[j] ?? "").trim()])));
  return { header, rows };
}

/** Parse "1,234.50", "(12.00)" (accounting negative), "$5" into a number, or null. */
export function toNumber(value) {
  if (value == null) return null;
  let s = String(value).trim();
  if (s === "") return null;
  let negative = false;
  if (/^\(.*\)$/.test(s)) {
    negative = true;
    s = s.slice(1, -1);
  }
  s = s.replace(/[$,\s]/g, "");
  if (!/^-?\d*\.?\d+(e-?\d+)?$/i.test(s)) return null;
  const n = Number(s);
  return negative ? -n : n;
}

// Work in integer hundredths so 0.1 + 0.2 style float drift never creates a false mismatch.
const toCents = (n) => Math.round(n * 100);

function keyOf(row, keys) {
  return keys.map((k) => (row[k] ?? "").trim().toUpperCase()).join(" | ");
}

/**
 * Group rows by key and total each measure.
 * Rows whose measure is not numeric are collected as problems instead of being treated as 0.
 */
export function aggregate(rows, keys, measures) {
  const groups = new Map();
  const problems = [];
  rows.forEach((row, i) => {
    const key = keyOf(row, keys);
    if (!groups.has(key)) groups.set(key, { key, rows: 0, totals: Object.fromEntries(measures.map((m) => [m, 0])) });
    const g = groups.get(key);
    g.rows++;
    for (const m of measures) {
      const n = toNumber(row[m]);
      if (n === null && (row[m] ?? "").trim() !== "") problems.push({ line: i + 2, column: m, value: row[m] });
      else if (n !== null) g.totals[m] += toCents(n);
    }
  });
  return { groups, problems };
}

/**
 * Reconcile a source extract against a report output.
 *
 * @param {object[]} sourceRows
 * @param {object[]} reportRows
 * @param {{keys: string[], measures: string[], tolerance?: number}} options
 *   tolerance is an absolute amount (e.g. 0.01) allowed per measure.
 * @returns {{summary, results, problems}}
 */
export function reconcile(sourceRows, reportRows, { keys, measures, tolerance = 0 }) {
  if (!keys?.length) throw new Error("Pick at least one key column");
  if (!measures?.length) throw new Error("Pick at least one measure column");

  const src = aggregate(sourceRows, keys, measures);
  const rep = aggregate(reportRows, keys, measures);
  const tol = toCents(tolerance);
  const allKeys = [...new Set([...src.groups.keys(), ...rep.groups.keys()])].sort();

  const results = allKeys.map((key) => {
    const a = src.groups.get(key);
    const b = rep.groups.get(key);
    if (!a) return { key, status: "missing_in_source", diffs: {}, report: b.totals };
    if (!b) return { key, status: "missing_in_report", diffs: {}, source: a.totals };
    const diffs = {};
    let worst = 0;
    for (const m of measures) {
      const d = b.totals[m] - a.totals[m];
      diffs[m] = d / 100;
      worst = Math.max(worst, Math.abs(d));
    }
    return { key, status: worst <= tol ? "match" : "mismatch", diffs, source: a.totals, report: b.totals };
  });

  const count = (s) => results.filter((r) => r.status === s).length;
  const grand = Object.fromEntries(
    measures.map((m) => {
      const s = [...src.groups.values()].reduce((t, g) => t + g.totals[m], 0);
      const r = [...rep.groups.values()].reduce((t, g) => t + g.totals[m], 0);
      return [m, { source: s / 100, report: r / 100, diff: (r - s) / 100 }];
    }),
  );

  // Convert stored cents back to amounts for display.
  for (const r of results) {
    for (const side of ["source", "report"]) {
      if (r[side]) r[side] = Object.fromEntries(Object.entries(r[side]).map(([m, c]) => [m, c / 100]));
    }
  }

  return {
    summary: {
      keys: allKeys.length,
      match: count("match"),
      mismatch: count("mismatch"),
      missing_in_report: count("missing_in_report"),
      missing_in_source: count("missing_in_source"),
      grand,
    },
    results,
    problems: {
      source: src.problems,
      report: rep.problems,
    },
  };
}

/** Turn reconciliation results into CSV text for download. */
export function resultsToCsv(results, measures) {
  const esc = (v) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const head = ["key", "status", ...measures.flatMap((m) => [`${m}_source`, `${m}_report`, `${m}_diff`])];
  const lines = results.map((r) =>
    [r.key, r.status, ...measures.flatMap((m) => [r.source?.[m], r.report?.[m], r.diffs[m]])].map(esc).join(","),
  );
  return [head.join(","), ...lines].join("\n");
}
