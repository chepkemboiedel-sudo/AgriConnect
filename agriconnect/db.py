"""SQLite data layer.

Every table carries a ``tenant_id``. The access helpers always filter by
tenant, which is how AgriConnect enforces tenant isolation in this slice.
(The production target is PostgreSQL + pgvector; the schema maps 1:1.)
"""
from __future__ import annotations
import json
import sqlite3
import time
from typing import Any, Optional

from . import config


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  TEXT NOT NULL,
    title      TEXT NOT NULL,
    source     TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   TEXT NOT NULL,
    document_id INTEGER NOT NULL,
    ord         INTEGER NOT NULL,
    text        TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES documents(id)
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   TEXT NOT NULL,
    sku         TEXT NOT NULL,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    price       REAL NOT NULL,
    stock       INTEGER NOT NULL,
    unit        TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  TEXT NOT NULL,
    name       TEXT NOT NULL,
    phone      TEXT,
    email      TEXT,
    notes      TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id     TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    contact_id    INTEGER,
    status        TEXT NOT NULL DEFAULT 'bot',   -- bot | waiting_staff | staff | closed
    rating        INTEGER,                       -- customer CSAT: 1 = up, -1 = down
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    tenant_id       TEXT NOT NULL,
    role            TEXT NOT NULL,              -- customer | assistant | staff | system
    text            TEXT NOT NULL,
    meta            TEXT,                        -- JSON: tool, sources, abstained, counts
    created_at      REAL NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE TABLE IF NOT EXISTS handoffs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    tenant_id       TEXT NOT NULL,
    reason          TEXT NOT NULL,
    created_at      REAL NOT NULL,
    resolved        INTEGER NOT NULL DEFAULT 0
);
"""


def init_db(reset: bool = False) -> None:
    conn = get_conn()
    try:
        if reset:
            for t in ("handoffs", "messages", "conversations", "chunks",
                      "documents", "products", "contacts", "tenants"):
                conn.execute(f"DROP TABLE IF EXISTS {t}")
        conn.executescript(SCHEMA)
        # Lightweight migration: add contact_id to an older conversations table.
        cols = [r[1] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()]
        if "contact_id" not in cols:
            conn.execute("ALTER TABLE conversations ADD COLUMN contact_id INTEGER")
        if "rating" not in cols:
            conn.execute("ALTER TABLE conversations ADD COLUMN rating INTEGER")
        conn.commit()
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Tenant boundary
# ----------------------------------------------------------------------
def tenant_exists(conn: sqlite3.Connection, tenant_id: str) -> bool:
    row = conn.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    return row is not None


def list_tenants() -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT id, name FROM tenants ORDER BY name").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Supplier onboarding: create a tenant and upload its documents / catalog
# ----------------------------------------------------------------------
def create_tenant(tenant_id: str, name: str) -> dict:
    """Create a new supplier (tenant). Idempotent: returns created=False if it exists."""
    conn = get_conn()
    try:
        if conn.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone():
            return {"id": tenant_id, "name": name, "created": False}
        conn.execute("INSERT INTO tenants (id, name) VALUES (?, ?)", (tenant_id, name))
        conn.commit()
        return {"id": tenant_id, "name": name, "created": True}
    finally:
        conn.close()


def add_document(tenant_id: str, title: str, source: str, body: str) -> dict:
    """Store an approved document and index it per tenant.

    The body is split on blank lines into chunks (same as the seed), so the
    TF-IDF index picks it up automatically on the next query.
    """
    now = time.time()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO documents (tenant_id, title, source, created_at) VALUES (?, ?, ?, ?)",
            (tenant_id, title, source, now),
        )
        doc_id = cur.lastrowid
        n = 0
        for ord_, para in enumerate(p.strip() for p in body.split("\n\n")):
            if para:
                conn.execute(
                    "INSERT INTO chunks (tenant_id, document_id, ord, text) VALUES (?, ?, ?, ?)",
                    (tenant_id, doc_id, ord_, para),
                )
                n += 1
        conn.commit()
        return {"document_id": int(doc_id), "chunks": n}
    finally:
        conn.close()


def add_product(tenant_id: str, sku: str, name: str, category: str,
                price: float, stock: int, unit: str, description: str) -> dict:
    """Add one catalog item for a tenant."""
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO products (tenant_id, sku, name, category, price, stock, unit, description)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tenant_id, sku, name, category, float(price), int(stock), unit, description),
        )
        conn.commit()
        return {"id": int(cur.lastrowid), "sku": sku}
    finally:
        conn.close()


def update_product(tenant_id: str, product_id: int, fields: dict) -> Optional[dict]:
    """Update allowed fields of a product (tenant-scoped). Returns the row or None."""
    allowed = ("sku", "name", "category", "price", "stock", "unit", "description")
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM products WHERE id = ? AND tenant_id = ?",
                           (product_id, tenant_id)).fetchone()
        if not row:
            return None
        if sets:
            cols = ", ".join(f"{k} = ?" for k in sets)
            conn.execute(f"UPDATE products SET {cols} WHERE id = ? AND tenant_id = ?",
                         (*sets.values(), product_id, tenant_id))
            conn.commit()
            row = conn.execute("SELECT * FROM products WHERE id = ? AND tenant_id = ?",
                               (product_id, tenant_id)).fetchone()
        return dict(row)
    finally:
        conn.close()


def delete_product(tenant_id: str, product_id: int) -> bool:
    """Delete a catalog item (tenant-scoped). Returns True if removed."""
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM products WHERE id = ? AND tenant_id = ?",
                           (product_id, tenant_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def count_documents(tenant_id: str) -> int:
    conn = get_conn()
    try:
        return int(conn.execute(
            "SELECT COUNT(*) FROM documents WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()[0])
    finally:
        conn.close()


def list_documents(tenant_id: str) -> list[dict]:
    """Documents for a tenant with their chunk counts, for admin management."""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, title, source, created_at FROM documents WHERE tenant_id = ?"
            " ORDER BY id DESC", (tenant_id,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["chunks"] = int(conn.execute(
                "SELECT COUNT(*) FROM chunks WHERE document_id = ? AND tenant_id = ?",
                (d["id"], tenant_id),
            ).fetchone()[0])
            out.append(d)
        return out
    finally:
        conn.close()


def delete_document(tenant_id: str, document_id: int) -> bool:
    """Delete a document and its chunks (tenant-scoped). Returns True if removed."""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id FROM documents WHERE id = ? AND tenant_id = ?",
            (document_id, tenant_id),
        ).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM chunks WHERE document_id = ? AND tenant_id = ?",
                     (document_id, tenant_id))
        conn.execute("DELETE FROM documents WHERE id = ? AND tenant_id = ?",
                     (document_id, tenant_id))
        conn.commit()
        return True
    finally:
        conn.close()


def tenant_summary(tenant_id: str) -> dict:
    """Counts of what a tenant has, for the onboarding/admin page."""
    conn = get_conn()
    try:
        def c(sql):
            return int(conn.execute(sql, (tenant_id,)).fetchone()[0])
        return {
            "tenant_id": tenant_id,
            "documents": c("SELECT COUNT(*) FROM documents WHERE tenant_id = ?"),
            "chunks": c("SELECT COUNT(*) FROM chunks WHERE tenant_id = ?"),
            "products": c("SELECT COUNT(*) FROM products WHERE tenant_id = ?"),
            "contacts": c("SELECT COUNT(*) FROM contacts WHERE tenant_id = ?"),
            "conversations": c("SELECT COUNT(*) FROM conversations WHERE tenant_id = ?"),
        }
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Contact records (basic CRM, tenant-scoped)
# ----------------------------------------------------------------------
def _find_or_create_contact(conn: sqlite3.Connection, tenant_id: str, name: str,
                            phone: Optional[str] = None, email: Optional[str] = None) -> int:
    row = conn.execute(
        "SELECT id FROM contacts WHERE tenant_id = ? AND LOWER(name) = LOWER(?)",
        (tenant_id, name),
    ).fetchone()
    if row:
        cid = int(row["id"])
        if phone or email:
            conn.execute(
                "UPDATE contacts SET phone = COALESCE(?, phone), email = COALESCE(?, email) WHERE id = ?",
                (phone or None, email or None, cid),
            )
        return cid
    cur = conn.execute(
        "INSERT INTO contacts (tenant_id, name, phone, email, notes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (tenant_id, name, phone or None, email or None, None, time.time()),
    )
    return int(cur.lastrowid)


def get_contact(tenant_id: str, contact_id: int) -> Optional[dict]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM contacts WHERE id = ? AND tenant_id = ?", (contact_id, tenant_id)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_contacts(tenant_id: str) -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM conversations v WHERE v.contact_id = c.id) AS conversations "
            "FROM contacts c WHERE c.tenant_id = ? ORDER BY c.name",
            (tenant_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_contact(tenant_id: str, contact_id: int, phone: str = "",
                   email: str = "", notes: str = "") -> Optional[dict]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT 1 FROM contacts WHERE id = ? AND tenant_id = ?", (contact_id, tenant_id)
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE contacts SET phone = ?, email = ?, notes = ? WHERE id = ? AND tenant_id = ?",
            (phone or None, email or None, notes or None, contact_id, tenant_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_contact(tenant_id, contact_id)


def get_contact_for_conversation(tenant_id: str, conversation_id: int) -> Optional[dict]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT c.* FROM contacts c "
            "JOIN conversations v ON v.contact_id = c.id "
            "WHERE v.id = ? AND v.tenant_id = ?",
            (conversation_id, tenant_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Conversations & messages (always tenant-scoped)
# ----------------------------------------------------------------------
def create_conversation(tenant_id: str, customer_name: str,
                        phone: Optional[str] = None, email: Optional[str] = None) -> int:
    now = time.time()
    conn = get_conn()
    try:
        contact_id = _find_or_create_contact(conn, tenant_id, customer_name, phone, email)
        cur = conn.execute(
            "INSERT INTO conversations (tenant_id, customer_name, contact_id, status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'bot', ?, ?)",
            (tenant_id, customer_name, contact_id, now, now),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def get_conversation(tenant_id: str, conversation_id: int) -> Optional[dict]:
    """Return the conversation ONLY if it belongs to tenant_id (isolation)."""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ? AND tenant_id = ?",
            (conversation_id, tenant_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def set_conversation_status(tenant_id: str, conversation_id: int, status: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE conversations SET status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (status, time.time(), conversation_id, tenant_id),
        )
        conn.commit()
    finally:
        conn.close()


def resolve_conversation(tenant_id: str, conversation_id: int) -> None:
    """Mark a conversation solved: close it and flag its handoff(s) resolved.
    Closed conversations drop off the staff inbox queue; the resolved flag on
    the handoff feeds resolution metrics."""
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE conversations SET status = 'closed', updated_at = ?"
            " WHERE id = ? AND tenant_id = ?",
            (time.time(), conversation_id, tenant_id),
        )
        conn.execute(
            "UPDATE handoffs SET resolved = 1"
            " WHERE conversation_id = ? AND tenant_id = ?",
            (conversation_id, tenant_id),
        )
        conn.commit()
    finally:
        conn.close()


def set_rating(tenant_id: str, conversation_id: int, rating: int) -> bool:
    """Record a customer satisfaction rating (1 = up, -1 = down) on a conversation."""
    conn = get_conn()
    try:
        cur = conn.execute(
            "UPDATE conversations SET rating = ? WHERE id = ? AND tenant_id = ?",
            (rating, conversation_id, tenant_id),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_message(tenant_id: str, conversation_id: int, role: str, text: str,
                meta: Optional[dict] = None) -> dict:
    now = time.time()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO messages (conversation_id, tenant_id, role, text, meta, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (conversation_id, tenant_id, role, text,
             json.dumps(meta) if meta else None, now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, conversation_id, tenant_id),
        )
        conn.commit()
        return {
            "id": int(cur.lastrowid), "conversation_id": conversation_id,
            "role": role, "text": text, "meta": meta or {}, "created_at": now,
        }
    finally:
        conn.close()


def get_messages(tenant_id: str, conversation_id: int) -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? AND tenant_id = ? ORDER BY id",
            (conversation_id, tenant_id),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["meta"] = json.loads(d["meta"]) if d["meta"] else {}
            out.append(d)
        return out
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Products (tenant-scoped catalog lookup)
# ----------------------------------------------------------------------
def search_products(tenant_id: str, terms: list[str], limit: int = 5) -> list[dict]:
    if not terms:
        return []
    conn = get_conn()
    try:
        clause = " OR ".join(["LOWER(name) LIKE ? OR LOWER(description) LIKE ? OR LOWER(category) LIKE ?"] * len(terms))
        params: list[Any] = [tenant_id]
        for t in terms:
            like = f"%{t.lower()}%"
            params.extend([like, like, like])
        rows = conn.execute(
            f"SELECT * FROM products WHERE tenant_id = ? AND ({clause}) LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def all_products(tenant_id: str) -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM products WHERE tenant_id = ?", (tenant_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def count_products(tenant_id: str) -> int:
    conn = get_conn()
    try:
        return int(conn.execute(
            "SELECT COUNT(*) FROM products WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()[0])
    finally:
        conn.close()


# ----------------------------------------------------------------------
# Handoffs / staff inbox
# ----------------------------------------------------------------------
def create_handoff(tenant_id: str, conversation_id: int, reason: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO handoffs (conversation_id, tenant_id, reason, created_at) VALUES (?, ?, ?, ?)",
            (conversation_id, tenant_id, reason, time.time()),
        )
        conn.commit()
    finally:
        conn.close()


def usage_metrics() -> dict:
    """Aggregate live usage across all tenants for the metrics dashboard."""
    conn = get_conn()
    try:
        convs = conn.execute("SELECT tenant_id, status FROM conversations").fetchall()
        msgs = conn.execute("SELECT role, meta FROM messages").fetchall()
        tenants = {t["id"]: t["name"] for t in conn.execute("SELECT id, name FROM tenants").fetchall()}

        by_tenant = {tid: {"name": name, "conversations": 0} for tid, name in tenants.items()}
        status_counts: dict[str, int] = {}
        for c in convs:
            status_counts[c["status"]] = status_counts.get(c["status"], 0) + 1
            if c["tenant_id"] in by_tenant:
                by_tenant[c["tenant_id"]]["conversations"] += 1

        roles: dict[str, int] = {}
        tool_usage: dict[str, int] = {}
        reasons: dict[str, int] = {}
        tokens_in = tokens_out = 0
        cost_usd = 0.0
        abstentions = 0
        for m in msgs:
            roles[m["role"]] = roles.get(m["role"], 0) + 1
            if m["role"] != "assistant" or not m["meta"]:
                continue
            meta = json.loads(m["meta"])
            tool = meta.get("tool") or "none"
            tool_usage[tool] = tool_usage.get(tool, 0) + 1
            tokens_in += meta.get("tokens_in", 0) or 0
            tokens_out += meta.get("tokens_out", 0) or 0
            cost_usd += meta.get("cost_usd", 0) or 0
            if meta.get("abstained"):
                abstentions += 1
            if meta.get("reason"):
                reasons[meta["reason"]] = reasons.get(meta["reason"], 0) + 1

        ho_rows = conn.execute("SELECT resolved FROM handoffs").fetchall()
        handoffs_total = len(ho_rows)
        handoffs_resolved = sum(1 for h in ho_rows if h["resolved"])
        rate_rows = conn.execute(
            "SELECT rating FROM conversations WHERE rating IS NOT NULL").fetchall()
        ratings_up = sum(1 for r in rate_rows if r["rating"] == 1)
        ratings_down = sum(1 for r in rate_rows if r["rating"] == -1)

        assistant_turns = roles.get("assistant", 0)
        resolved_by_bot = assistant_turns - sum(reasons.values())
        return {
            "conversations": len(convs),
            "status_counts": status_counts,
            "by_tenant": list(by_tenant.values()),
            "messages": roles,
            "assistant_turns": assistant_turns,
            "tool_usage": tool_usage,
            "handoffs": sum(reasons.values()),
            "handoff_reasons": reasons,
            "handoffs_total": handoffs_total,
            "handoffs_resolved": handoffs_resolved,
            "ratings_up": ratings_up,
            "ratings_down": ratings_down,
            "abstentions": abstentions,
            "resolved_by_assistant": max(resolved_by_bot, 0),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "est_cost_usd": round(cost_usd, 6),
        }
    finally:
        conn.close()


def _conv_preview(conn, c: dict, tenant_id: str) -> dict:
    """Attach the last message and most recent handoff reason to a conversation."""
    last = conn.execute(
        "SELECT text, role FROM messages WHERE conversation_id = ? AND tenant_id = ?"
        " ORDER BY id DESC LIMIT 1",
        (c["id"], tenant_id),
    ).fetchone()
    ho = conn.execute(
        "SELECT reason FROM handoffs WHERE conversation_id = ? AND tenant_id = ?"
        " ORDER BY id DESC LIMIT 1",
        (c["id"], tenant_id),
    ).fetchone()
    c["last_message"] = last["text"] if last else ""
    c["last_role"] = last["role"] if last else ""
    c["reason"] = ho["reason"] if ho else ""
    return c


def inbox_conversations(tenant_id: str) -> list[dict]:
    """Conversations that need or have staff attention, with context preview."""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE tenant_id = ? AND status IN ('waiting_staff','staff')"
            " ORDER BY updated_at DESC",
            (tenant_id,),
        ).fetchall()
        return [_conv_preview(conn, dict(r), tenant_id) for r in rows]
    finally:
        conn.close()


def conversation_history(tenant_id: str, limit: int = 100) -> list[dict]:
    """All conversations for a tenant (any status), newest first, for reference."""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE tenant_id = ?"
            " ORDER BY updated_at DESC LIMIT ?",
            (tenant_id, limit),
        ).fetchall()
        return [_conv_preview(conn, dict(r), tenant_id) for r in rows]
    finally:
        conn.close()
