# AgriConnect AI — Update #1 demo slice

A single, integrated customer-support platform for agricultural input suppliers.
The assistant answers from **approved supplier documents** and a **live product
catalog**, cites its sources, **abstains** when it isn't sure, and **hands off to
staff** with the full conversation and the evidence it checked — all with
**per-tenant isolation**.

> One codebase, one process, one command to run. No branch/emulator switching.

---

## 1. Run it (Windows, ~30 seconds)

```powershell
cd "Agri Connect"
./run.ps1
```

`run.ps1` installs the two dependencies (`fastapi`, `uvicorn`), seeds the sample
database on first run, and starts the server. It prints the URLs — it
auto-selects a free port (8000, or the next open one):

- **Customer chat:** `http://127.0.0.1:8000/`
- **Staff inbox:**   `http://127.0.0.1:8000/inbox`

Prefer manual steps?

```powershell
python -m pip install -r requirements.txt
python -m agriconnect.seed      # create/reset the sample data (optional)
python -m agriconnect           # start the server
```

To reset the data to a clean state before recording: `python -m agriconnect.seed`.

### Optional: use a real LLM
The app runs **fully offline** by default (local TF-IDF retrieval + extractive,
cited answers). To have answers written by a model instead, copy `.env.example`
to `.env` and add a key:

- **Google Gemini (free tier)** — get a key at
  [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey) and set
  `GEMINI_API_KEY=...`. Default model: `gemini-3.5-flash-lite` (override with
  `AGRI_GEMINI_MODEL`). Gemini is called over plain HTTPS — no extra package.
- **OpenAI** — set `OPENAI_API_KEY=...` (and `pip install openai`).

The provider is auto-detected from whichever key is present (Gemini wins if both
are set); force one with `AGRI_PROVIDER=local|openai|gemini`. The provider chip
in the header reflects the choice. Your key stays in `.env` (git-ignored) and is
only sent to the provider you choose.

### Deploy it (free hosting)
The app is a single process, so it hosts anywhere that runs a Python web service.

- **Render (easiest):** push to GitHub, then on render.com choose
  **New → Blueprint** and pick the repo — [`render.yaml`](render.yaml) configures a
  free web service. Paste your `GEMINI_API_KEY` when prompted (stored as a secret).
- **Any Docker host** (Hugging Face Spaces, Fly.io, Cloud Run, Railway): build the
  included [`Dockerfile`](Dockerfile). Set `GEMINI_API_KEY` in the host's env; the
  app listens on `$PORT` (default 8000) and seeds its sample data on first boot.

On free tiers the SQLite file is ephemeral — that's fine here: the app re-seeds the
demo tenants, catalog and documents automatically on each cold start.

---

## 2. Demo script (follow your overview-slide order)

Open the **customer chat**, pick **GreenHarvest Agri Supplies**, start a chat as
"Jane", then:

| # | Say this | What it shows |
|---|----------|---------------|
| 1 | `What spacing do you recommend for hybrid maize?` | **Grounded answer** from a document, with a *(Source: …)* citation and source chips |
| 2 | `How much is NPK 23:23:0 and is it in stock?` | **Product-lookup tool** — exact price + live stock from the catalog |
| 3 | `Is DAP fertilizer in stock?` | Tool returns an **out-of-stock** item honestly |
| 4 | `Can I return opened fertilizer for a refund?` | Grounded answer from the **returns policy** doc |
| 5 | `What will the weather be next week?` | **Abstention → handoff** (no approved evidence) |
| 6 | `I'd like to speak to a human about a bulk order.` | **Explicit handoff** request |

Now open the **staff inbox** (new tab), pick **GreenHarvest**:
- The conversation is waiting, tagged with the **reason** for handoff.
- Open it: you see the **whole thread** plus **"What the assistant checked"**
  (the retrieved sources and similarity scores).
- Type a reply and **Send as staff** — switch back to the chat tab and the
  staff reply appears in the **same** conversation.

**Multi-tenant isolation** (strong moment): in the chat, switch the supplier to
**FarmDirect Co-op**, start a new chat, and ask
`How much is Shangi potato seed?` → FarmDirect **has** it. Switch back to
**GreenHarvest** and ask the same → it is **not in that catalog**, so the
assistant says so and hands off. Each supplier only ever sees its own catalog,
documents, and conversations (the API returns **403** on any cross-tenant read).

---

## 2b. Evaluation & metrics (Update #2)

Compare the three configurations — **model-only vs. retrieval vs. retrieval+tools** — on one
labeled benchmark, and report accuracy per slice plus estimated model spend:

```powershell
python -m agriconnect.evaluate
```

This prints the comparison table and writes `agriconnect/data/eval_results.json`. The same results,
plus live usage (tool usage, handoffs, token/cost totals), are shown in the app at **`/metrics`**.

Current local result (47 cases, six slices): accuracy **32% → 66% → 98%** as retrieval then tools are
added, and retrieval+tools has the **lowest cost per resolved task** (the catalog tool answers product
questions with no model call). The sixth slice, **`hard`**, is a stress test (paraphrases, off-domain
questions that borrow on-topic words, out-of-catalog items, cross-tenant probes, a prompt-override
attempt); the full config scores 88% there — the one documented miss is a weather/forecast question that
borrows farming words and gets planting guidance instead of abstaining (a precision gap in intent
detection). Spend figures are *estimated* at gpt-4o-mini rates unless a real `OPENAI_API_KEY`
is set — the local run makes no API calls.

Key files: `benchmark.py` (labeled cases + scorer), `evaluate.py` (runs the 3 configs),
`cost.py` (token→USD estimate), `agent.py` `respond(mode=...)` (one decision core, three modes).

## 3. Code walkthrough guide (for the video, ~3 min)

Everything lives under `agriconnect/`. Suggested path to talk through:

| File | What to explain |
|------|-----------------|
| `main.py` | The **FastAPI boundary**. `require_tenant` / `require_conversation` enforce tenant access on every data route — this is where isolation lives (cross-tenant → 403). |
| `agent.py` | The **agent** (`run_agent`): human-request → handoff; product/price → catalog tool; else → document retrieval with a **fixed step budget** and an **abstention gate**. |
| `retrieval.py` | **Retrieval** — a per-tenant TF-IDF + cosine index over document chunks. `search()` is the single seam we'll swap for embeddings + pgvector later. |
| `llm.py` | **Grounded answer generation** that adapts: OpenAI (constrained to the sources) if a key is set, otherwise a cited extractive answer. |
| `db.py` | SQLite schema + access helpers. Every table carries `tenant_id`; every query filters by it. |
| `seed.py` | Synthetic data: 2 tenants, 50 catalog products, 8 original supplier documents (chunked). |
| `static/` | The chat UI (`index.html` / `app.js`) and staff inbox (`inbox.html` / `inbox.js`). |

Good concepts to name on camera: **RAG** (retrieve → ground → cite),
**abstention** (coverage + similarity gate before answering), **tool use**
(catalog lookup vs. document retrieval), **handoff with context**, and
**tenant isolation** at the API boundary.

---

## 4. How this maps to the proposal

This slice is faithful to the proposed architecture, with pragmatic choices so
it runs anywhere for Update #1:

| Proposal (production target) | Update #1 slice | Why |
|------|------|-----|
| Next.js + TypeScript UI | Static UI served by FastAPI | One process, nothing to build, easy to demo |
| PostgreSQL + pgvector | SQLite + in-process TF-IDF | Zero install on Windows; `search()` is a clean swap point |
| Hosted LLM + embeddings | Local by default, OpenAI if a key is set | Demo never blocks on an API key or quota |

**Planned next (Update #2):** swap retrieval to real embeddings + pgvector,
compare *model-only vs. retrieval vs. retrieval+tools* on a labelled benchmark,
and report accuracy and model spend.

---

## 5. What's intentionally out of scope for now
Real authentication (staff "login" is a name field), WhatsApp/email/voice
channels, orders/payments, and advanced analytics — all listed as future work in
the proposal.

---

### Project layout
```
Agri Connect/
├─ agriconnect/
│  ├─ main.py          FastAPI app + tenant boundary + routes
│  ├─ agent.py         routing, tools, abstention, handoff
│  ├─ retrieval.py     per-tenant TF-IDF retrieval (RAG seam)
│  ├─ llm.py           grounded answer (local or OpenAI)
│  ├─ db.py            SQLite schema + tenant-scoped access
│  ├─ seed.py          sample tenants / catalog / documents
│  ├─ __main__.py      `python -m agriconnect` launcher
│  └─ static/          chat + staff inbox UIs
├─ requirements.txt
├─ .env.example        copy to .env to enable a real LLM
└─ run.ps1             one-command launcher
```
