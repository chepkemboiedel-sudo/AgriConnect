"use strict";
// Staff inbox client. Lists handed-off conversations for the selected tenant,
// shows the full thread plus the evidence the assistant had, and lets staff reply.

const api = {
  tenants: () => fetch("/api/tenants").then(r => r.json()),
  list: (tenant) => fetch(`/api/inbox?tenant=${encodeURIComponent(tenant)}`).then(r => r.json()),
  detail: (cid, tenant) => fetch(`/api/inbox/${cid}?tenant=${encodeURIComponent(tenant)}`).then(r => r.json()),
  reply: (cid, tenant, staff_name, text) =>
    fetch(`/api/inbox/${cid}/reply`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tenant, staff_name, text })
    }).then(r => r.json()),
  contact: (cid, tenant, phone, email, notes) =>
    fetch(`/api/inbox/${cid}/contact`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tenant, phone, email, notes })
    }).then(r => r.json()),
  resolve: (cid, tenant) =>
    fetch(`/api/inbox/${cid}/resolve`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tenant })
    }).then(r => r.json()),
  history: (tenant) => fetch(`/api/history?tenant=${encodeURIComponent(tenant)}`).then(r => r.json()),
};

const EMPTY_DETAIL = `<div class="empty-detail"><div class="empty-icon">✳</div>` +
  `<h2>Your inbox, in sync</h2><p>Select a conversation to read the full thread, ` +
  `review what the assistant checked, and reply to the customer.</p>` +
  `<span class="empty-status"><i></i> Ready for your reply</span></div>`;

let state = { tenant: null, cid: null, poll: null, scope: "open", items: [] };
const $ = id => document.getElementById(id);
const esc = s => (s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const REASON_LABEL = {
  customer_requested_human: "Customer asked for a human",
  insufficient_evidence: "No supporting evidence found",
  model_abstained: "Assistant abstained",
  product_not_found: "Item not in this catalog",
};

const STATUS_LABEL = {
  waiting_staff: "waiting",
  staff: "in progress",
  closed: "resolved",
  bot: "self-served",
};

function setScope(scope) {
  state.scope = scope;
  $("tabOpen").classList.toggle("active", scope === "open");
  $("tabHistory").classList.toggle("active", scope === "history");
  loadList();
}

async function loadList() {
  if (!state.tenant) return;
  try {
    state.items = await (state.scope === "history" ? api.history(state.tenant) : api.list(state.tenant));
  } catch (e) { return; }
  renderList();
}

function renderList() {
  const list = $("list");
  const term = (($("search") && $("search").value) || "").trim().toLowerCase();
  const sf = ($("statusFilter") && $("statusFilter").value) || "";
  const items = (state.items || []).filter(c =>
    (!term || (c.customer_name || "").toLowerCase().includes(term)) &&
    (!sf || c.status === sf));
  if (!items.length) {
    const base = state.scope === "history" ? "No conversations yet." : "No conversations need attention.";
    list.innerHTML = `<p class="muted">${(term || sf) ? "No matching conversations." : base}</p>`;
    return;
  }
  list.innerHTML = items.map(c => `
    <div class="conv-item ${c.id === state.cid ? "active" : ""} ${c.status === "closed" ? "resolved" : ""}" data-cid="${c.id}">
      <div class="name">${esc(c.customer_name)}
        <span class="badge">${STATUS_LABEL[c.status] || esc(c.status)}</span></div>
      ${c.reason ? `<div class="reason">${esc(REASON_LABEL[c.reason] || c.reason)}</div>` : ""}
      <div class="preview">${esc((c.last_role === "customer" ? "" : c.last_role + ": ") + c.last_message).slice(0, 90)}</div>
    </div>`).join("");
  list.querySelectorAll(".conv-item").forEach(el =>
    el.onclick = () => openConvo(parseInt(el.dataset.cid, 10)));
}

async function openConvo(cid) {
  state.cid = cid;
  const d = await api.detail(cid, state.tenant);
  const msgs = d.messages.filter(m => m.role !== "system").map(m => {
    const who = m.role === "customer" ? esc(d.conversation.customer_name)
      : m.role === "staff" ? "Staff" : "AgriConnect";
    return `<div class="msg ${m.role}"><div class="bubble"><div class="who">${who}</div>${esc(m.text)}</div></div>`;
  }).join("");

  let evidence = "";
  if (d.assistant_evidence && d.assistant_evidence.length) {
    evidence = `<div class="evidence"><h4>What the assistant checked</h4>` +
      d.assistant_evidence.map(s =>
        `<div class="src"><b>${esc(s.title)}</b> <span class="muted">(score ${s.score ?? "-"})</span>` +
        (s.text ? `<div class="muted">${esc(s.text).slice(0, 180)}…</div>` : "") + `</div>`).join("") +
      `</div>`;
  }
  const reason = d.handoff_reason ? `<div class="reason" style="margin-bottom:8px">Reason: ${esc(REASON_LABEL[d.handoff_reason] || d.handoff_reason)}</div>` : "";

  const ct = d.contact || {};
  const contact = `
    <div class="evidence" style="border-style:solid">
      <h4>Contact record</h4>
      <div class="row">
        <input class="text" id="cPhone" placeholder="Phone" value="${esc(ct.phone)}" />
        <input class="text" id="cEmail" placeholder="Email" value="${esc(ct.email)}" />
      </div>
      <div class="row" style="margin-top:8px">
        <input class="text" id="cNotes" placeholder="Notes (e.g. repeat customer, prefers WhatsApp)" value="${esc(ct.notes)}" />
        <button class="btn secondary" id="saveContactBtn">Save</button>
      </div>
      <div class="hint" id="contactMsg"></div>
    </div>`;

  $("detail").innerHTML = `
    <div class="row" style="justify-content:space-between">
      <h2 style="margin:0">${esc(d.conversation.customer_name)}</h2>
      <span class="badge">${esc(d.conversation.status)}</span>
    </div>
    ${reason}
    ${contact}
    <div id="thread" style="max-height:38vh;overflow-y:auto;margin-top:10px">${msgs}</div>
    ${evidence}
    <div class="row" style="margin-top:10px">
      <input class="text" id="reply" placeholder="Reply to the customer as staff…" />
      <button class="btn" id="replyBtn">Send as staff</button>
      <button class="btn secondary" id="resolveBtn" title="Close this conversation and remove it from the queue">Mark resolved ✓</button>
    </div>`;
  $("replyBtn").onclick = sendReply;
  $("reply").addEventListener("keydown", e => { if (e.key === "Enter") sendReply(); });
  $("saveContactBtn").onclick = saveContact;
  $("resolveBtn").onclick = resolveConvo;
  const t = $("thread"); t.scrollTop = t.scrollHeight;
}

async function sendReply() {
  const input = $("reply");
  const text = input.value.trim();
  if (!text || !state.cid) return;
  input.value = "";
  await api.reply(state.cid, state.tenant, $("staffName").value.trim() || "Staff", text);
  await openConvo(state.cid);
  await loadList();
}

async function resolveConvo() {
  if (!state.cid) return;
  try { await api.resolve(state.cid, state.tenant); } catch (e) { return; }
  state.cid = null;
  $("detail").innerHTML = EMPTY_DETAIL;
  await loadList();
}

async function saveContact() {
  if (!state.cid) return;
  const el = $("contactMsg");
  try {
    await api.contact(state.cid, state.tenant, $("cPhone").value.trim(),
      $("cEmail").value.trim(), $("cNotes").value.trim());
    el.textContent = "Contact saved."; el.style.color = "var(--forest)";
  } catch (e) {
    el.textContent = "Could not save contact."; el.style.color = "#9a3b2f";
  }
}

async function init() {
  const sel = $("tenant");
  const tenants = await api.tenants();
  sel.innerHTML = tenants.map(t => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
  state.tenant = sel.value;
  sel.onchange = () => { state.tenant = sel.value; state.cid = null;
    $("detail").innerHTML = EMPTY_DETAIL; loadList(); };
  $("tabOpen").onclick = () => setScope("open");
  $("tabHistory").onclick = () => setScope("history");
  $("search").oninput = renderList;
  $("statusFilter").onchange = renderList;
  await loadList();
  if (state.poll) clearInterval(state.poll);
  state.poll = setInterval(loadList, 3000);
}

init();
