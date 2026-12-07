# AgriConnect AI — Update #2 Talking Script (teleprompter)

*Pure spoken words, in order. Read straight through (~8–9 min). Section markers tell you what to be looking at; everything else is said aloud. For exact click-by-click steps, use Update2-Narration-Script.md.*

---

## ▶ SLIDES

Hi, I'm Edel Kiprop, and this is Progress Update #2 for AgriConnect AI — a customer-support platform for agricultural input suppliers. The theme of this update is evaluation. The assistant already worked; now I measure it. I compare three configurations — the model on its own, the model with document retrieval, and the model with retrieval plus tools — on the same set of questions, and I report both accuracy and model spend.

Here's where the project stands. Eight of ten features are done. The five from Update #1 are stable and integrated, and there are three new ones this update: an evaluation harness, a metrics dashboard, and per-turn cost logging. The headline is in the box at the bottom: accuracy climbs from 26 percent, to 69 percent, to 100 percent as I add retrieval and then tools — and the full configuration is also the cheapest per resolved task.

On these two slides are the feature details. The core platform carried forward from Update #1, and underneath it I refactored the agent so it can run in each of the three evaluation configurations from one shared piece of code. The three new items this update are the benchmark, the dashboard, and token-and-cost logging on every turn.

This slide is the core of the update, so let me slow down. I built a benchmark of thirty-nine labeled cases across five slices: grounded document answers, product questions, unanswerable questions, requests for a human, and tenant isolation. The model on its own scores 26 percent — with no retrieval it has nothing to ground on, so it can't answer the real questions. Adding retrieval jumps it to 69 percent: now it grounds answers from the documents and hands off safely when it's unsure, but it still can't give exact stock levels. Adding the product tool takes it to 100 percent. And look at cost: because the catalog tool answers product questions without calling the model at all, the full configuration actually spends the least per resolved task. More capability and lower cost per resolution.

It's a solo project, so I own all the features. Looking ahead, the plan is to finish the document-upload interface and contact records, expand the benchmark, do a dry run, and freeze features before the December 7th final. Now let me show it running.

## ▶ DEMO

First, a quick recap of the live assistant, since this part was in Update #1. I'll ask a question that should be answered from the supplier's documents — and you can see it gives a grounded answer with a citation. Now a price-and-stock question — and it uses the catalog tool to return the exact price and live stock. And when I ask something with no approved source, like the weather, it abstains and hands off to a staff member instead of guessing.

Now the new work. First, the evaluation. I run it from the command line. This runs all thirty-nine cases through the three configurations, scores accuracy on each slice, and estimates model spend. You can see the same progression — 26, 69, and 100 percent — and that the full configuration makes the fewest model calls per resolved task.

The same results are built into the app, on the metrics dashboard. At the top is the accuracy matrix by configuration and slice — green is high, red is zero — so you can see exactly where each configuration gains ground. Below that is the estimated model spend per run. And at the bottom is live usage from real conversations: which tools were used, how many handoffs and why, and the running token and cost totals.

Every turn is logged, so to show that's live — I'll send one more question in the chat, come back to the dashboard, and the counts and the estimated spend tick up. And this is all one integrated application: a single codebase, a single database, nothing switched or faked.

## ▶ CODE

Let me show the code. The key change this update is this function, respond. I pulled the agent's decision logic into one place that takes a mode — model-only, retrieval, or full. Model-only skips retrieval and tools; retrieval adds grounding and handoff; full adds the product tool on top. The important part is that the live app calls this in full mode, and the evaluator calls the exact same function in each mode. So the comparison measures the real system, not a separate mock-up.

This file is the benchmark itself: thirty-nine cases, each labeled with a slice and an expected outcome — answer, abstain, or hand off — and a scorer that checks the agent's actual result against that expectation.

This is the evaluator. It runs every case through all three modes, tallies accuracy per slice, and adds up token usage. It writes the results to a JSON file that the dashboard reads, and prints the table you saw in the terminal.

Model spend is estimated here. I count the tokens for each turn and price them at gpt-4o-mini's published rates. I call it an estimate because, running locally, the system makes no real API calls — but the moment a real key is configured, this same accounting applies to actual usage.

Finally, two small endpoints expose all this: one serves the saved evaluation, and the other aggregates live usage from the message log — tools used, handoff reasons, tokens, and cost — which the metrics page renders.

So this update turns a working assistant into a measured one. It's a reproducible, three-way comparison that shows retrieval and tools each add accuracy, and that routing catalog questions to a tool is also the most cost-efficient choice. Thanks for watching.
