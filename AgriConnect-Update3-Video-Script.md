# AgriConnect AI — Weekly Update #3 — 7+ minute video script

Record a screen-share in **this exact order** (slides → demo → code). Target **7–8 minutes**.
Before recording: start the app so the header shows `provider: gemini`.

```powershell
$env:AGRI_PROVIDER = "gemini"   # your GEMINI_API_KEY is already set
py -m agriconnect
```
Open `http://127.0.0.1:8000/` (customer chat), `/inbox`, `/admin`, `/metrics` in four tabs.

---

## PART 1 — SLIDES  (~2:00)
Open `AgriConnect-Progress-Update-3.pptx` full-screen.

- **Title (0:00–0:15):** "This is Weekly Update #3 for AgriConnect AI — a multi-tenant support assistant for agricultural input suppliers. This update takes it to feature-complete, adds a free Gemini provider, and makes it hostable."
- **Progress at a glance (0:15–0:45):** read the ten highlights; "every item is done — the platform is feature-complete and still one integrated codebase; the benchmark holds at 32 → 66 → 98%."
- **Feature summary — new, 1 of 2 & 2 of 2 (0:45–1:30):** walk the rows: redesign, conversation history, resolve + single-tab, inbox search/filter, admin edit/delete, the completed upload UI; then contacts, CSAT, resolution metrics, Gemini, hosting, the handoff fix. "Solo project, so the Owner is me on every row."
- **Core platform — stable (1:30–1:45):** "the Update #1–#2 features still work inside the same codebase."
- **Evaluation (1:45–2:00):** "47 labeled cases, six slices, three configurations — 32 → 66 → 98%; the full config is cheapest per resolved task; on Gemini's free tier the real cost is $0." Mention Work breakdown + What's next in one line.

## PART 2 — DEMO  (~3:30)  — ONE seamless demo, no switching projects
Do everything in the running app, in the order the feature slides list.

1. **Customer chat / grounded + Gemini (2:00–2:45):** pick **GreenHarvest**, chat as "Jane".
   - `What spacing do you recommend for hybrid maize?` → grounded answer **with a citation** (note the header says `provider: gemini`).
   - `How much is NPK 23:23:0 and is it in stock?` → **product tool**, exact price + live stock.
2. **Abstain + handoff (2:45–3:10):**
   - `What will the weather be next week?` → **abstains / hands off**.
   - `I'd like to talk to a staff member.` → **explicit handoff** (the fix this update).
3. **Staff inbox — history, search, resolve (3:10–3:55):** open `/inbox`, GreenHarvest.
   - Show the **queue**, the **search box** and **status filter**; open the waiting chat; show **"what the assistant checked"**; type a reply, **Send as staff**; then **Mark resolved** — all in **one tab**.
   - Switch to the customer tab → the staff reply is in the **same** conversation; a **👍/👎 rating** now shows on the resolved chat — click 👍.
4. **Admin — upload + edit/delete (3:55–4:40):** open `/admin`.
   - Show create supplier / upload document / add catalog (the finished upload UI).
   - In **Manage**, change a product's price/stock → **Save**; delete a document. (New this update.)
5. **Multi-tenant isolation (4:40–5:00):** back in chat, switch to **FarmDirect**, ask `How much is Shangi potato seed?` → it has it; switch to **GreenHarvest**, same question → not in its catalog, so it hands off. "Each supplier only sees its own data — cross-tenant reads return 403."
6. **Metrics (5:00–5:30):** open `/metrics` → conversations, **handoffs resolved**, **customer rating** tile, est. spend, and the 3-config evaluation table.

## PART 3 — CODE WALKTHROUGH  (~1:45)
Open the editor on the `agriconnect/` package.

- **`main.py` (5:30–5:55):** the FastAPI boundary; `require_tenant` / `require_conversation` → 403/404; the startup hook that **self-seeds** so a hosted deploy comes up ready.
- **`agent.py` (5:55–6:20):** routing — human cue → handoff, product → catalog tool, else retrieval; the **abstention gate**; the widened staff-member cues (this update's fix).
- **`llm.py` + `config.py` (6:20–6:55):** adaptive provider; `_gemini_answer()` calls Gemini over plain HTTPS (no SDK); `PROVIDER` auto-detects `GEMINI_API_KEY`; grounding enforced in the prompt.
- **`db.py` (6:55–7:10):** `tenant_id` on every table/query; new helpers for CRUD, ratings, and the metrics counts.
- **Hosting (7:10–7:30):** show `Dockerfile`, `render.yaml`, `Procfile`; "one command, binds `$PORT`, re-seeds on boot — deployable to Render free tier."

**Close (7:30):** "Everything is in one integrated codebase, measured at 98%, running on a free Gemini key, and ready to host. Thanks for watching."

---
### Checklist before you upload
- [ ] Header shows `provider: gemini` during the demo.
- [ ] Re-seed first for a clean state: `py -m agriconnect.seed`.
- [ ] Video ≥ 7:00, elements in order (slides → demo → code).
- [ ] Put the YouTube link on the **title slide** (and in the submission).
