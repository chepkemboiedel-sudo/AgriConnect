# AgriConnect AI — Update #2 Video Narration Script

**Target length:** ~8–9 minutes (requirement is 7+).
**Order (do not change):** Slides → Demo → Code.
**Legend:** plain text = read aloud · `[ACTION]` = what to do on screen · *(~time)* = running clock.
**Update #2 theme:** the system is now **measured** — a 3-config comparison with accuracy and model spend.

**Before you record:** reseed clean data, run the evaluation once so the dashboard has fresh results, then start the server:
```
python -m agriconnect.seed
python -m agriconnect.evaluate
python -m agriconnect
```
Have the **customer chat** and **metrics** tabs open on the port it prints.

---

## PART 1 — SLIDES  *(target 0:00 – 2:00)*

`[Open AgriConnect-Progress-Update-2.pptx, press F5 — Slide 1.]`

> Hi, I'm Edel Kiprop — this is Progress Update #2 for AgriConnect AI. The theme this update is
> evaluation: I now measure the system, comparing model-only, retrieval, and retrieval-plus-tools
> on the same questions, and reporting both accuracy and model spend.

`[Slide 2 — Progress at a glance.]`

> Eight of ten features are done. The five from Update #1 are stable; the three new ones this update
> are the evaluation harness, the metrics dashboard, and per-turn cost logging. The headline result,
> in the box: accuracy climbs 26% to 69% to 100% as I add retrieval and then tools — and
> retrieval-plus-tools is also the cheapest per resolved task.

`[Slides 3 and 4 — feature tables.]`

> The core platform carried forward and, underneath, I refactored the agent so it can run in each of
> the three evaluation configurations. These three are new this update: the benchmark, the dashboard,
> and token-and-cost logging on every turn.

`[Slide 5 — Evaluation results. Slow down here.]`

> This is the core of the update. Thirty-nine labeled cases across five slices — grounded answers,
> product questions, abstention, handoff, and tenant isolation. Model-only scores 26%: with no
> retrieval it can't ground anything. Retrieval jumps to 69% — it grounds answers and hands off
> safely, but still can't give exact stock. Retrieval-plus-tools hits 100%. And on cost: because the
> catalog tool answers product questions with no model call, the full configuration spends the least
> per resolved task.

`[Slides 6 and 7 — work breakdown, what's next; then Esc.]`

> It's a solo project. Next is finishing the upload UI and contacts, expanding the benchmark, and the
> dry run before the December 7th final. Let me show it running.

---

## PART 2 — DEMO  *(target 2:00 – 5:00)*

`[Customer chat tab. Supplier = GreenHarvest. Start chat. Quick recap — these are from Update #1.]`

> Quick recap of the live assistant: a grounded answer with a citation...

`[Type: What spacing do you recommend for hybrid maize?  — Enter.]`

> ...a catalog lookup with live stock...

`[Type: How much is NPK 23:23:0 and is it in stock?  — Enter.]`

> ...and it abstains and hands off when it has no evidence.

`[Type: What will the weather be next week?  — Enter.]`

> Now the new work. First, the evaluation — I run it from the command line.

`[Switch to the terminal. Run:  python -m agriconnect.evaluate ]`

> It runs all 39 cases through the three configurations and prints accuracy per slice and estimated
> model spend. You can see the same 26, 69, 100 percent progression, and that retrieval-plus-tools
> makes the fewest model calls per resolved task.

`[Switch to the Metrics tab (http://127.0.0.1:<port>/metrics). Scroll slowly.]`

> The same results are in the app, on the metrics dashboard. The accuracy matrix by configuration and
> slice — green is high, red is zero. Below it, estimated model spend per run. And at the bottom,
> live usage from real conversations: tool usage, handoffs by reason, and running token and cost
> totals.

`[Switch back to the chat, send one more message, e.g.:  Is DAP fertilizer in stock?  — Enter. Then back to Metrics, let it refresh.]`

> Every turn is logged, so when I ask one more question and come back, the live counts and the
> estimated spend tick up. The whole thing is one integrated app — one codebase, one database.

---

## PART 3 — CODE WALKTHROUGH  *(target 5:00 – 8:15, aim 3+ minutes)*

`[VS Code. Open agriconnect/agent.py — the respond() function and MODES.]`

> The key change this update is here. I pulled the decision logic into one function, respond, that
> takes a mode: model-only, retrieval, or full. Model-only skips retrieval and tools; retrieval adds
> grounding and handoff; full adds the product tool. The live app calls respond in full mode, and the
> evaluator calls the exact same function in each mode — so the comparison measures the real system,
> not a mock-up.

`[Open agriconnect/benchmark.py.]`

> This is the labeled benchmark: 39 cases, each tagged with a slice and an expected outcome — answer,
> abstain, or handoff — plus a scorer that checks the agent's result against that expectation.

`[Open agriconnect/evaluate.py.]`

> The evaluator runs every case through all three modes, tallies accuracy per slice, and sums token
> usage. It writes a JSON results file that the dashboard reads, and prints the table you saw.

`[Open agriconnect/cost.py.]`

> Model spend is estimated here: I count tokens and price them at gpt-4o-mini's published rates. It's
> labeled an estimate because the local run makes no real API calls — but the moment a real key is
> set, the same accounting applies to actual usage.

`[Open agriconnect/main.py — the /api/eval and /api/metrics routes — and briefly agriconnect/db.py usage_metrics().]`

> Two small endpoints expose this: one serves the saved evaluation, the other aggregates live usage
> from the message log — tool usage, handoff reasons, tokens, and cost — which the metrics page
> renders.

> So this update turns a working assistant into a measured one: a reproducible three-way comparison
> showing that retrieval and tools each add accuracy, and that routing catalog questions to a tool is
> also the most cost-efficient. Thanks for watching.

`[Stop recording.]`

---

### Quick checklist
- [ ] Reseeded, **evaluation run**, server restarted, Lab/other tabs closed
- [ ] Mic on, correct screen captured (10-second test take first)
- [ ] Slides → Demo → Code, in that order
- [ ] Code section runs at least 3 minutes
- [ ] Total over 7 minutes
- [ ] Upload to YouTube as **Unlisted**; submit the link + AgriConnect-Progress-Update-2.pptx
