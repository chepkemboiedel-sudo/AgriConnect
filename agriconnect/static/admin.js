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

async function jsend(method, url, body) {
  const opt = { method, headers: { "Content-Type": "application/json" } };
  if (body) opt.body = JSON.stringify(body);
  const r = await fetch(url, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}
const jpatch = (url, body) => jsend("PATCH", url, body);
const jdelete = url => jsend("DELETE", url);

function msg(el, text, ok = true) {
  el.textContent = text;
  el.className = "hint " + (ok ? "ok" : "err");
}

async function loadTenants() {
  const tenants = await fetch("/api/tenants").then(r => r.json());
  for (const sel of [$("docTenant"), $("prodTenant"), $("manageTenant")]) {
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
    await refreshSummary(); await renderManage();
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
    await refreshSummary(); await renderManage();
  } catch (e) { msg($("prodMsg"), e.message, false); }
}

function renderProducts(products) {
  if (!products.length) return `<p class="muted">No catalog items.</p>`;
  let h = `<table class="grid manage-grid"><tr><th>SKU</th><th>Name</th>` +
    `<th>Price</th><th>Stock</th><th></th></tr>`;
  for (const p of products) {
    h += `<tr data-pid="${p.id}">` +
      `<td>${esc(p.sku)}</td>` +
      `<td>${esc(p.name)}</td>` +
      `<td><input class="manage-input p-price" type="number" step="0.01" min="0" value="${p.price}"></td>` +
      `<td><input class="manage-input p-stock" type="number" min="0" value="${p.stock}"></td>` +
      `<td class="manage-actions">` +
      `<button class="btn secondary p-save" type="button">Save</button>` +
      `<button class="btn danger p-del" type="button">Delete</button></td></tr>`;
  }
  return h + `</table>`;
}

function renderDocuments(docs) {
  if (!docs.length) return `<p class="muted">No documents.</p>`;
  return docs.map(d =>
    `<div class="manage-doc" data-did="${d.id}">` +
    `<div><b>${esc(d.title)}</b> <span class="muted">(${d.chunks} chunk${d.chunks === 1 ? "" : "s"}` +
    `${d.source ? " · " + esc(d.source) : ""})</span></div>` +
    `<button class="btn danger d-del" type="button">Delete</button></div>`).join("");
}

async function renderManage() {
  const tenant = $("manageTenant").value;
  if (!tenant) return;
  const t = encodeURIComponent(tenant);
  try {
    const [products, docs] = await Promise.all([
      fetch(`/api/tenants/${t}/products`).then(r => r.json()),
      fetch(`/api/tenants/${t}/documents`).then(r => r.json()),
    ]);
    $("manageProducts").innerHTML = renderProducts(products);
    $("manageDocuments").innerHTML = renderDocuments(docs);
    wireManage(tenant);
  } catch (e) {
    $("manageProducts").innerHTML = `<p class="hint err">${esc(e.message)}</p>`;
  }
}

function flash(btn, text) {
  const orig = btn.textContent;
  btn.textContent = text;
  btn.disabled = true;
  setTimeout(() => { btn.textContent = orig; btn.disabled = false; }, 1200);
}

function wireManage(tenant) {
  const t = encodeURIComponent(tenant);
  $("manageProducts").querySelectorAll("tr[data-pid]").forEach(tr => {
    const pid = tr.dataset.pid;
    tr.querySelector(".p-save").onclick = async e => {
      const price = parseFloat(tr.querySelector(".p-price").value);
      const stock = parseInt(tr.querySelector(".p-stock").value, 10);
      try {
        await jpatch(`/api/tenants/${t}/products/${pid}`, { price, stock });
        flash(e.target, "Saved ✓");
      } catch (err) { alert(err.message); }
    };
    tr.querySelector(".p-del").onclick = async () => {
      if (!confirm("Delete this catalog item?")) return;
      try {
        await jdelete(`/api/tenants/${t}/products/${pid}`);
        await renderManage(); await refreshSummary();
      } catch (err) { alert(err.message); }
    };
  });
  $("manageDocuments").querySelectorAll("[data-did]").forEach(el => {
    el.querySelector(".d-del").onclick = async () => {
      if (!confirm("Delete this document and its indexed chunks?")) return;
      try {
        await jdelete(`/api/tenants/${t}/documents/${el.dataset.did}`);
        await renderManage(); await refreshSummary();
      } catch (err) { alert(err.message); }
    };
  });
}

async function init() {
  await loadTenants();
  await refreshSummary();
  await renderManage();
  $("createTenantBtn").onclick = createTenant;
  $("uploadDocBtn").onclick = uploadDoc;
  $("addProdBtn").onclick = addProduct;
  $("manageTenant").onchange = renderManage;
}
init();
