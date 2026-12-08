"use strict";
// Metrics & evaluation dashboard. Reads the saved eval comparison (/api/eval)
// and live usage counts (/api/metrics).

const $ = id => document.getElementById(id);
const esc = s => (s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pct = v => Math.round(v * 100) + "%";
const SLICE_LABEL = { grounded: "Grounded", product: "Product", unanswerable: "Abstain", human: "Handoff", isolation: "Isolation", hard: "Hard" };

function accColor(v) {
  // light -> forest green scale
  if (v >= 0.999) return "#2C5F2D";
  if (v >= 0.75) return "#5a8a4f";
  if (v >= 0.5) return "#97BC62";
  if (v >= 0.25) return "#DDE8C8";
  return "#F0E3E3";
}
function accText(v) { return v >= 0.5 ? "#fff" : "#1C2B1C"; }

async function loadEval() {
  const data = await fetch("/api/eval").then(r => r.json());
  if (!data.available) {
    $("evalMeta").textContent = "No evaluation has been run yet.";
    $("evalNote").style.display = "block";
    $("evalNote").textContent = data.hint || "Run: python -m agriconnect.evaluate";
    return;
  }
  const modes = data.modes, res = data.results, slices = data.slices;
  $("evalMeta").textContent =
    `${data.n_cases} labeled cases · generated ${data.generated_at} · provider: ${data.provider}`;

  // overall bars
  $("overallBars").innerHTML = modes.map((m, i) => {
    const acc = res[m].accuracy;
    return `<div class="bar-col">
      <div class="bar-val">${pct(acc)}</div>
      <div class="bar b${i + 1}" style="height:${Math.max(acc * 100, 2)}%"></div>
      <div class="bar-lbl">${esc(res[m].label)}</div>
    </div>`;
  }).join("");

  // accuracy table (slices x modes)
  let html = `<table class="grid"><tr><th>Configuration</th><th>Overall</th>` +
    slices.map(s => `<th>${SLICE_LABEL[s] || s}</th>`).join("") + `</tr>`;
  for (const m of modes) {
    const r = res[m];
    const cell = v => `<td><span class="acc" style="background:${accColor(v)};color:${accText(v)}">${pct(v)}</span></td>`;
    html += `<tr><td>${esc(r.label)}</td>${cell(r.accuracy)}` +
      slices.map(s => cell(r.by_slice[s].accuracy)).join("") + `</tr>`;
  }
  html += `</table>`;
  $("accTable").innerHTML = html;

  if (data.estimated) {
    $("evalNote").style.display = "block";
    $("evalNote").innerHTML =
      "Model-spend figures are <b>estimated</b>: the local run makes no real API calls; " +
      "token usage is priced at gpt-4o-mini rates. Running locally, “Model only” abstains on " +
      "everything (no grounding), which is why its Abstain score is high but it answers nothing.";
  }

  // cost table
  let ct = `<table class="grid"><tr><th>Configuration</th><th>Model calls</th><th>Tokens</th>` +
    `<th>Spend (USD)</th><th>USD / resolved task</th></tr>`;
  for (const m of modes) {
    const c = res[m].cost;
    ct += `<tr><td>${esc(res[m].label)}</td><td>${c.model_calls}</td>` +
      `<td>${(c.tokens_in + c.tokens_out).toLocaleString()}</td>` +
      `<td>$${c.total_usd.toFixed(5)}</td><td>$${c.usd_per_resolved.toFixed(6)}</td></tr>`;
  }
  ct += `</table>`;
  $("costTable").innerHTML = ct;
}

async function loadLive() {
  const m = await fetch("/api/metrics").then(r => r.json());
  const up = m.ratings_up || 0, down = m.ratings_down || 0;
  $("liveStats").innerHTML = [
    ["Conversations", m.conversations, ""],
    ["Handoffs resolved", `${m.handoffs_resolved || 0}/${m.handoffs_total || 0}`,
      `${m.resolved_by_assistant || 0} self-served by assistant`],
    ["Customer rating", (up + down) ? `${up}\u{1F44D} ${down}\u{1F44E}` : "—",
      (up + down) ? `${Math.round(up / (up + down) * 100)}% helpful` : "no ratings yet"],
    ["Est. model spend", "$" + (m.est_cost_usd || 0).toFixed(5),
      `${(m.tokens_in + m.tokens_out).toLocaleString()} tokens`],
  ].map(([lbl, num, sub]) =>
    `<div class="stat"><div class="num">${num}</div><div class="lbl">${lbl}</div>` +
    (sub ? `<div class="sub">${sub}</div>` : "") + `</div>`).join("");

  const tools = m.tool_usage || {};
  const toolLabel = { doc_retrieval: "Document retrieval", product_lookup: "Product tool", none: "No tool (handoff)" };
  $("toolUsage").innerHTML = Object.keys(tools).length
    ? Object.entries(tools).map(([k, v]) =>
        `<div class="kv"><span class="k">${toolLabel[k] || k}</span><span class="v">${v}</span></div>`).join("")
    : `<p class="muted">No assistant turns yet.</p>`;

  const reasons = m.handoff_reasons || {};
  const rLabel = { customer_requested_human: "Customer asked for a human", insufficient_evidence: "No supporting evidence",
    model_abstained: "Assistant abstained", product_not_found: "Item not in catalog" };
  $("reasons").innerHTML = Object.keys(reasons).length
    ? Object.entries(reasons).map(([k, v]) =>
        `<div class="kv"><span class="k">${rLabel[k] || k}</span><span class="v">${v}</span></div>`).join("")
    : `<p class="muted">No handoffs yet.</p>`;
}

async function init() {
  try { await loadEval(); } catch (e) { $("evalMeta").textContent = "Could not load evaluation."; }
  try { await loadLive(); } catch (e) {}
  setInterval(() => loadLive().catch(() => {}), 4000);
}
init();
