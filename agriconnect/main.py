"""FastAPI application: the single integrated boundary for AgriConnect.

Serves the customer chat UI, the staff inbox UI, and the JSON API. Every
request that touches tenant data goes through ``require_tenant`` /
``require_conversation``, which is where tenant isolation is enforced.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import agent, config, db, seed

app = FastAPI(title="AgriConnect AI", version="0.1.0")


@app.on_event("startup")
def _ensure_db() -> None:
    """Create tables, and seed sample data if the database is empty.

    Seeding on startup means a hosted deploy (where the app is started with
    ``uvicorn agriconnect.main:app`` rather than ``python -m agriconnect``)
    comes up with the demo tenants, catalog and documents already in place.
    """
    db.init_db(reset=False)
    if not db.list_tenants():
        print("Empty database - seeding sample data...")
        seed.seed()


# ---------------------------------------------------------------------------
# Tenant boundary helpers
# ---------------------------------------------------------------------------
def require_tenant(tenant: str | None) -> str:
    """Validate the tenant id. This is the 'verify tenant access' boundary."""
    if not tenant:
        raise HTTPException(status_code=400, detail="Missing tenant")
    conn = db.get_conn()
    try:
        if not db.tenant_exists(conn, tenant):
            raise HTTPException(status_code=404, detail="Unknown tenant")
    finally:
        conn.close()
    return tenant


def require_conversation(tenant: str, conversation_id: int) -> dict:
    """Fetch a conversation, refusing cross-tenant access with 403."""
    convo = db.get_conversation(tenant, conversation_id)
    if convo is None:
        # Exists under another tenant? Still a 403 -> no information leak.
        raise HTTPException(status_code=403, detail="Not authorized for this conversation")
    return convo


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class NewConversation(BaseModel):
    tenant: str
    customer_name: str = "Guest"


class CustomerMessage(BaseModel):
    tenant: str
    text: str


class StaffReply(BaseModel):
    tenant: str
    staff_name: str = "Staff"
    text: str


class NewTenant(BaseModel):
    id: str
    name: str


class NewDocument(BaseModel):
    title: str
    source: str = "uploaded"
    body: str


class NewProduct(BaseModel):
    sku: str
    name: str
    category: str = "General"
    price: float = 0.0
    stock: int = 0
    unit: str = "unit"
    description: str = ""


class ContactUpdate(BaseModel):
    tenant: str
    phone: str = ""
    email: str = ""
    notes: str = ""


class ResolveConversation(BaseModel):
    tenant: str


class ProductUpdate(BaseModel):
    sku: Optional[str] = None
    name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = None
    stock: Optional[int] = None
    unit: Optional[str] = None
    description: Optional[str] = None


class Rating(BaseModel):
    tenant: str
    rating: int  # 1 = helpful, -1 = not helpful


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "provider": config.PROVIDER}


@app.get("/api/tenants")
def tenants() -> list[dict]:
    return db.list_tenants()


@app.get("/api/metrics")
def metrics() -> dict:
    """Live usage counts across all tenants (for the metrics dashboard)."""
    return db.usage_metrics()


@app.get("/api/eval")
def eval_results() -> dict:
    """Latest saved evaluation comparison, or a hint to run it."""
    path = Path(config.DATA_DIR) / "eval_results.json"
    if not path.exists():
        return {"available": False,
                "hint": "Run:  python -m agriconnect.evaluate"}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["available"] = True
    return data


# ---- Supplier onboarding: create tenant + upload documents / catalog --------
@app.post("/api/tenants")
def create_tenant(body: NewTenant) -> dict:
    tid = body.id.strip().lower().replace(" ", "-")
    name = body.name.strip()
    if not tid or not name:
        raise HTTPException(status_code=400, detail="Tenant id and name are required")
    return db.create_tenant(tid, name)


@app.get("/api/tenants/{tenant}/summary")
def tenant_summary(tenant: str) -> dict:
    tenant = require_tenant(tenant)
    return db.tenant_summary(tenant)


@app.post("/api/tenants/{tenant}/documents")
def upload_document(tenant: str, body: NewDocument) -> dict:
    tenant = require_tenant(tenant)
    if not body.title.strip() or not body.body.strip():
        raise HTTPException(status_code=400, detail="Document title and body are required")
    return db.add_document(tenant, body.title.strip(), body.source.strip() or "uploaded", body.body)


@app.post("/api/tenants/{tenant}/products")
def upload_product(tenant: str, body: NewProduct) -> dict:
    tenant = require_tenant(tenant)
    if not body.sku.strip() or not body.name.strip():
        raise HTTPException(status_code=400, detail="Product SKU and name are required")
    return db.add_product(tenant, body.sku.strip(), body.name.strip(),
                          body.category.strip() or "General", body.price, body.stock,
                          body.unit.strip() or "unit", body.description.strip())


@app.get("/api/tenants/{tenant}/documents")
def list_documents(tenant: str) -> list[dict]:
    tenant = require_tenant(tenant)
    return db.list_documents(tenant)


@app.delete("/api/tenants/{tenant}/documents/{document_id}")
def delete_document(tenant: str, document_id: int) -> dict:
    tenant = require_tenant(tenant)
    if not db.delete_document(tenant, document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"deleted": True}


@app.get("/api/tenants/{tenant}/products")
def list_products(tenant: str) -> list[dict]:
    tenant = require_tenant(tenant)
    return db.all_products(tenant)


@app.patch("/api/tenants/{tenant}/products/{product_id}")
def edit_product(tenant: str, product_id: int, body: ProductUpdate) -> dict:
    tenant = require_tenant(tenant)
    fields = {k: v for k, v in {
        "sku": body.sku, "name": body.name, "category": body.category,
        "price": body.price, "stock": body.stock, "unit": body.unit,
        "description": body.description,
    }.items() if v is not None}
    updated = db.update_product(tenant, product_id, fields)
    if updated is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return updated


@app.delete("/api/tenants/{tenant}/products/{product_id}")
def remove_product(tenant: str, product_id: int) -> dict:
    tenant = require_tenant(tenant)
    if not db.delete_product(tenant, product_id):
        raise HTTPException(status_code=404, detail="Product not found")
    return {"deleted": True}


@app.get("/api/tenants/{tenant}/contacts")
def list_contacts(tenant: str) -> list[dict]:
    tenant = require_tenant(tenant)
    return db.list_contacts(tenant)


@app.post("/api/conversations")
def new_conversation(body: NewConversation) -> dict:
    tenant = require_tenant(body.tenant)
    cid = db.create_conversation(tenant, body.customer_name.strip() or "Guest")
    return {"conversation_id": cid, "tenant": tenant, "status": "bot"}


@app.get("/api/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: int, tenant: str) -> dict:
    tenant = require_tenant(tenant)
    convo = require_conversation(tenant, conversation_id)
    return {"status": convo["status"], "rating": convo.get("rating"),
            "messages": db.get_messages(tenant, conversation_id)}


@app.post("/api/conversations/{conversation_id}/rating")
def rate_conversation(conversation_id: int, body: Rating) -> dict:
    """Customer satisfaction rating for a (usually resolved) conversation."""
    tenant = require_tenant(body.tenant)
    require_conversation(tenant, conversation_id)
    if body.rating not in (1, -1):
        raise HTTPException(status_code=400, detail="rating must be 1 or -1")
    db.set_rating(tenant, conversation_id, body.rating)
    return {"rating": body.rating}


@app.post("/api/conversations/{conversation_id}/message")
def post_message(conversation_id: int, body: CustomerMessage) -> dict:
    tenant = require_tenant(body.tenant)
    require_conversation(tenant, conversation_id)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty message")
    reply = agent.run_agent(tenant, conversation_id, text)
    convo = db.get_conversation(tenant, conversation_id)
    return {"reply": reply, "status": convo["status"]}


# ---- Staff inbox ----------------------------------------------------------
@app.get("/api/inbox")
def inbox(tenant: str) -> list[dict]:
    tenant = require_tenant(tenant)
    return db.inbox_conversations(tenant)


@app.get("/api/history")
def history(tenant: str) -> list[dict]:
    """All conversations for a tenant (any status), for staff reference."""
    tenant = require_tenant(tenant)
    return db.conversation_history(tenant)


@app.get("/api/inbox/{conversation_id}")
def inbox_detail(conversation_id: int, tenant: str) -> dict:
    tenant = require_tenant(tenant)
    convo = require_conversation(tenant, conversation_id)
    messages = db.get_messages(tenant, conversation_id)
    # Surface the evidence the assistant had, for the staff member.
    context_sources: list[dict] = []
    reason = ""
    for m in messages:
        meta = m.get("meta") or {}
        if meta.get("sources"):
            context_sources = meta["sources"]
        if meta.get("reason"):
            reason = meta["reason"]
    return {
        "conversation": convo,
        "messages": messages,
        "handoff_reason": reason,
        "assistant_evidence": context_sources,
        "contact": db.get_contact_for_conversation(tenant, conversation_id),
    }


@app.post("/api/inbox/{conversation_id}/contact")
def update_contact(conversation_id: int, body: ContactUpdate) -> dict:
    """Staff updates the customer's contact record (phone / email / notes)."""
    tenant = require_tenant(body.tenant)
    require_conversation(tenant, conversation_id)
    contact = db.get_contact_for_conversation(tenant, conversation_id)
    if not contact:
        raise HTTPException(status_code=404, detail="No contact for this conversation")
    updated = db.update_contact(tenant, contact["id"], body.phone, body.email, body.notes)
    return {"contact": updated}


@app.post("/api/inbox/{conversation_id}/reply")
def inbox_reply(conversation_id: int, body: StaffReply) -> dict:
    tenant = require_tenant(body.tenant)
    require_conversation(tenant, conversation_id)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty reply")
    msg = db.add_message(tenant, conversation_id, "staff", text,
                         meta={"staff_name": body.staff_name})
    db.set_conversation_status(tenant, conversation_id, "staff")
    return {"reply": msg, "status": "staff"}


@app.post("/api/inbox/{conversation_id}/resolve")
def inbox_resolve(conversation_id: int, body: ResolveConversation) -> dict:
    """Staff marks a solved conversation resolved; it closes and leaves the queue."""
    tenant = require_tenant(body.tenant)
    require_conversation(tenant, conversation_id)
    db.resolve_conversation(tenant, conversation_id)
    return {"status": "closed", "resolved": True}


# ---------------------------------------------------------------------------
# Static UI
# ---------------------------------------------------------------------------
STATIC = Path(config.STATIC_DIR)


def _asset_version() -> str:
    """Max mtime of the static CSS/JS, so asset URLs change when the files do —
    cache-busting with no build step (browsers always load the latest)."""
    try:
        files = list(STATIC.glob("*.css")) + list(STATIC.glob("*.js"))
        return str(int(max(f.stat().st_mtime for f in files)))
    except Exception:
        return "1"


def _render_page(name: str) -> HTMLResponse:
    """Serve a page with a ?v=... version appended to its /static CSS & JS links."""
    html = (STATIC / name).read_text(encoding="utf-8")
    v = _asset_version()
    html = re.sub(r'(/static/[\w./-]+\.(?:css|js))"', rf'\1?v={v}"', html)
    return HTMLResponse(html)


@app.get("/")
def chat_ui() -> HTMLResponse:
    return _render_page("index.html")


@app.get("/inbox")
def inbox_ui() -> HTMLResponse:
    return _render_page("inbox.html")


@app.get("/metrics")
def metrics_ui() -> HTMLResponse:
    return _render_page("metrics.html")


@app.get("/admin")
def admin_ui() -> HTMLResponse:
    return _render_page("admin.html")


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.exception_handler(HTTPException)
async def _http_exc(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
