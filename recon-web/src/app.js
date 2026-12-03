// UI wiring for Recon. All reconciliation logic lives in recon.js.
import { parseCsv, reconcile, resultsToCsv } from "./recon.js";

const $ = (id) => document.getElementById(id);
const state = { source: null, report: null, last: null };

const SAMPLE_SOURCE = `plant,month,product,qty,net_amount
TOR,2026-09,Tissue,1200,"18,450.00"
TOR,2026-09,Towel,800,"12,010.50"
TOR,2026-10,Tissue,1150,"17,900.25"
MTL,2026-09,Tissue,900,"13,875.00"
MTL,2026-10,Tissue,950,"14,260.75"
MTL,2026-10,Towel,400,"6,020.00"
HFX,2026-10,Towel,300,"4,515.40"`;

const SAMPLE_REPORT = `plant,month,qty,net_amount
TOR,2026-09,2000,30460.50
TOR,2026-10,1150,17900.25
MTL,2026-09,900,13875.00
MTL,2026-10,1350,20250.75
WPG,2026-10,120,1800.00`;

const fmt = (n) =>
  n == null || Number.isNaN(n) ? "" : n.toLocaleString(undefined, Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const escapeHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const STATUS_LABEL = {
  match: "Match",
  mismatch: "Mismatch",
  missing_in_report: "Missing in report",
  missing_in_source: "Missing in source",
};

function setFile(side, name, text) {
  try {
    state[side] = { name, ...parseCsv(text) };
    $(`${side}Name`).textContent = `${name} · ${state[side].rows.length} rows`;
  } catch (e) {
    state[side] = null;
    $(`${side}Name`).textContent = `${name}: ${e.message}`;
  }
  refreshConfig();
}

function readInto(side, input) {
  const file = input.files?.[0];
  if (!file) return;
  file.text().then((t) => setFile(side, file.name, t));
}

function guessIsNumeric(rows, col) {
  const sample = rows.slice(0, 50).map((r) => r[col]).filter((v) => v !== "");
  return sample.length > 0 && sample.every((v) => /^\(?-?[$\d,.\s]+\)?$/.test(v));
}

function refreshConfig() {
  const { source, report } = state;
  if (!source || !report) return;
  const shared = source.header.filter((h) => report.header.includes(h));
  const keysBox = $("keyCols");
  const measuresBox = $("measureCols");
  keysBox.innerHTML = "";
  measuresBox.innerHTML = "";
  if (!shared.length) {
    $("error").textContent = "The two files have no column names in common.";
    $("configCard").hidden = false;
    return;
  }
  $("error").textContent = "";
  for (const col of shared) {
    const numeric = guessIsNumeric(source.rows, col) && guessIsNumeric(report.rows, col);
    keysBox.insertAdjacentHTML(
      "beforeend",
      `<label><input type="checkbox" name="key" value="${escapeHtml(col)}" ${numeric ? "" : "checked"}> ${escapeHtml(col)}</label>`,
    );
    measuresBox.insertAdjacentHTML(
      "beforeend",
      `<label><input type="checkbox" name="measure" value="${escapeHtml(col)}" ${numeric ? "checked" : ""}> ${escapeHtml(col)}</label>`,
    );
  }
  $("configCard").hidden = false;
}

function checked(name) {
  return [...document.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);
}

function run() {
  $("error").textContent = "";
  try {
    const keys = checked("key");
    const measures = checked("measure");
    const overlap = keys.filter((k) => measures.includes(k));
    if (overlap.length) throw new Error(`"${overlap[0]}" can't be both a key and a measure`);
    const tolerance = Number($("tolerance").value) || 0;
    const out = reconcile(state.source.rows, state.report.rows, { keys, measures, tolerance });
    state.last = { ...out, keys, measures };
    render();
  } catch (e) {
    $("error").textContent = e.message;
  }
}

function render() {
  const { summary, results, problems, keys, measures } = state.last;
  $("resultsCard").hidden = false;

  const stat = (label, value, cls) =>
    `<div class="stat ${cls}"><span class="num">${value}</span><span>${label}</span></div>`;
  $("stats").innerHTML =
    stat("groups", summary.keys, "") +
    stat("match", summary.match, "ok") +
    stat("mismatch", summary.mismatch, summary.mismatch ? "bad" : "") +
    stat("missing in report", summary.missing_in_report, summary.missing_in_report ? "warn" : "") +
    stat("missing in source", summary.missing_in_source, summary.missing_in_source ? "warn" : "");

  $("grand").innerHTML =
    `<table class="grand"><thead><tr><th>Grand total</th><th>Source</th><th>Report</th><th>Difference</th></tr></thead><tbody>` +
    measures
      .map((m) => {
        const g = summary.grand[m];
        return `<tr><td>${escapeHtml(m)}</td><td>${fmt(g.source)}</td><td>${fmt(g.report)}</td><td class="${g.diff ? "bad-text" : ""}">${fmt(g.diff)}</td></tr>`;
      })
      .join("") +
    `</tbody></table>`;

  const probs = [...problems.source.map((p) => ({ ...p, side: "source" })), ...problems.report.map((p) => ({ ...p, side: "report" }))];
  $("problems").innerHTML = probs.length
    ? `<p class="warn-box">${probs.length} value(s) could not be read as numbers and were left out of the totals, e.g. ${escapeHtml(probs[0].side)} line ${probs[0].line}, column "${escapeHtml(probs[0].column)}": "${escapeHtml(probs[0].value)}".</p>`
    : "";

  const filter = $("filter").value;
  const shown = results.filter((r) =>
    filter === "all" ? true : filter === "issues" ? r.status !== "match" : r.status === filter,
  );

  const head =
    `<thead><tr><th>${escapeHtml(keys.join(" | "))}</th><th>Status</th>` +
    measures.map((m) => `<th>${escapeHtml(m)} source</th><th>${escapeHtml(m)} report</th><th>${escapeHtml(m)} diff</th>`).join("") +
    `</tr></thead>`;
  const body = shown.length
    ? shown
        .map(
          (r) =>
            `<tr class="row-${r.status}"><td>${escapeHtml(r.key)}</td><td><span class="pill ${r.status}">${STATUS_LABEL[r.status]}</span></td>` +
            measures
              .map((m) => `<td>${fmt(r.source?.[m])}</td><td>${fmt(r.report?.[m])}</td><td>${r.diffs[m] ? fmt(r.diffs[m]) : ""}</td>`)
              .join("") +
            `</tr>`,
        )
        .join("")
    : `<tr><td colspan="${2 + measures.length * 3}" class="muted">Nothing to show for this filter.</td></tr>`;
  $("table").innerHTML = head + `<tbody>${body}</tbody>`;
}

function download() {
  if (!state.last) return;
  const blob = new Blob([resultsToCsv(state.last.results, state.last.measures)], { type: "text/csv" });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "reconciliation.csv" });
  a.click();
  URL.revokeObjectURL(a.href);
}

$("sourceFile").addEventListener("change", (e) => readInto("source", e.target));
$("reportFile").addEventListener("change", (e) => readInto("report", e.target));
$("loadSample").addEventListener("click", () => {
  setFile("source", "sample-erp-extract.csv", SAMPLE_SOURCE);
  setFile("report", "sample-dashboard.csv", SAMPLE_REPORT);
  // product is in the source only, so the sample groups by plant + month
  run();
});
$("run").addEventListener("click", run);
$("filter").addEventListener("change", () => state.last && render());
$("download").addEventListener("click", download);
