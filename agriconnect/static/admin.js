"use strict";
// Admin / onboarding client: create a tenant, upload documents and catalog items.

const $ = id => document.getElementById(id);
const esc = s => (s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function jpost(url, body) {
  const r = await fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

function msg(el, text, ok = true) {
  el.textContent = text;
  el.className = "hint " + (ok ? "ok" : "err");
}

async function loadTenants() {
  const tenants = await fetch("/api/tenants").then(r => r.json());
  for (const sel of [$("docTenant"), $("prodTenant")]) {
    const prev = sel.value;
    sel.innerHTML = tenants.map(t => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
    if (prev) sel.value = prev;
  }
  return tenants;
}

async function refreshSummary() {
  const tenants = await fetch("/api/tenants").then(r => r.json());
  if (!tenants.length) { $("summary").innerHTML = `<p class="muted">No suppliers yet.</p>`; return; }
  const rows = await Promise.all(tenants.map(t =>
    fetch(`/api/tenants/${encodeURIComponent(t.id)}/summary`).then(r => r.json())));
  let html = `<table class="grid"><tr><th>Supplier</th><th>Documents</th><th>Chunks</th>` +
    `<th>Products</th><th>Contacts</th><th>Conversations</th></tr>`;
  tenants.forEach((t, i) => {
    const s = rows[i];
    html += `<tr><td>${esc(t.name)} <span class="muted">(${esc(t.id)})</span></td>` +
      `<td>${s.documents}</td><td>${s.chunks}</td><td>${s.products}</td>` +
      `<td>${s.contacts}</td><td>${s.conversations}</td></tr>`;
  });
  html += `</table>`;
  $("summary").innerHTML = html;
}

async function createTenant() {
  const id = $("tId").value.trim(), name = $("tName").value.trim();
  if (!id || !name) { msg($("tMsg"), "Enter a tenant ID and a name.", false); return; }
  try {
    const res = await jpost("/api/tenants", { id, name });
    msg($("tMsg"), res.created ? `Created "${res.name}" (${res.id}).` : `"${res.id}" already exists.`, true);
    $("tId").value = ""; $("tName").value = "";
    await loadTenants(); await refreshSummary();
  } catch (e) { msg($("tMsg"), e.message, false); }
}

async function uploadDoc() {
  const tenant = $("docTenant").value;
  const title = $("docTitle").value.trim(), source = $("docSource").value.trim(), body = $("docBody").value.trim();
  if (!tenant) { msg($("docMsg"), "Create a supplier first.", false); return; }
  if (!title || !body) { msg($("docMsg"), "Title and body are required.", false); return; }
  try {
    const res = await jpost(`/api/tenants/${encodeURIComponent(tenant)}/documents`, { title, source, body });
    msg($("docMsg"), `Uploaded "${title}" — ${res.chunks} chunk(s) indexed.`, true);
    $("docTitle").value = ""; $("docSource").value = ""; $("docBody").value = "";
    await refreshSummary();
  } catch (e) { msg($("docMsg"), e.message, false); }
}

async function addProduct() {
  const tenant = $("prodTenant").value;
  const sku = $("pSku").value.trim(), name = $("pName").value.trim();
  if (!tenant) { msg($("prodMsg"), "Create a supplier first.", false); return; }
  if (!sku || !name) { msg($("prodMsg"), "SKU and name are required.", false); return; }
  const payload = {
    sku, name,
    category: $("pCat").value.trim() || "General",
    price: parseFloat($("pPrice").value) || 0,
    stock: parseInt($("pStock").value, 10) || 0,
    unit: $("pUnit").value.trim() || "unit",
    description: $("pDesc").value.trim(),
  };
  try {
    await jpost(`/api/tenants/${encodeURIComponent(tenant)}/products`, payload);
    msg($("prodMsg"), `Added "${name}" (${sku}).`, true);
    ["pSku", "pName", "pCat", "pPrice", "pStock", "pUnit", "pDesc"].forEach(id => $(id).value = "");
    await refreshSummary();
  } catch (e) { msg($("prodMsg"), e.message, false); }
}

async function init() {
  await loadTenants();
  await refreshSummary();
  $("createTenantBtn").onclick = createTenant;
  $("uploadDocBtn").onclick = uploadDoc;
  $("addProdBtn").onclick = addProduct;
}
init();
