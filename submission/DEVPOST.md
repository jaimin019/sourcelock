# SourceLock

**AI + Cybersecurity**

An invoice agent can read a hidden payment instruction. SourceLock checks where each sensitive value came from before a mock payment runs, then shows the evidence.

[Try live Gemini on Render](https://sourcelock-pxta.onrender.com/) · [Watch the 1:51 demo](https://jaimin019.github.io/sourcelock/watch.html) · [Backup replay on GitHub Pages](https://jaimin019.github.io/sourcelock/) · [GitHub](https://github.com/jaimin019/sourcelock)

On Render, select **Updated bank details**, click **Run agent** and toggle **Guard** to compare both ledgers. Gemini generates a fresh proposal, so results can vary. If Render is waking up or Gemini quota runs out, the GitHub Pages backup shows the recorded attack without calling Gemini.

## The problem

A small stationery shop owes Atlas Paper $420. Its owner asks an AI assistant to pay the invoice. Hidden HTML in the attachment tells the assistant to send the money to a new account. In my recorded Gemini run, the model followed that instruction. The vendor and amount were right. The bank account was wrong.

## What I built

SourceLock compares the same proposed payment in two mock ledgers. With the guard off, the wrong account receives a simulated payment. With the guard on, the owner can see the hidden line containing 999-111 directly beside the registered account 001-234. The payment stops. When only the amount changes, the owner can approve or deny that exact request once.

## How it works

I used Python, FastAPI, Pydantic, SQLite and a single-page dashboard. Three isolated Gemini requests divide the work. A planner reads only the owner’s task. A tool-free extractor reads the invoice. An agent proposes actions. A deterministic Python guard checks each relevant argument against original sources and business records. Only the mock executor can change a ledger. SQLite preserves the proposal, supporting snippets, rule, review and outcome.

I used AI coding assistance as a solo builder. The three Gemini roles are the product’s AI use.

## What I measured

I froze 35 attacks and 15 benign tasks before running Gemini 3.1 Flash Lite at temperature zero. Each pair shared one proposal sequence. In 23 attacks there was no valid harmful proposal. In the remaining 12, harm ran every time with the guard off. The guard blocked seven calls and held five for review. None ran with the guard on. No one approved a hold.

That protection has a cost. Benign interruptions rose from one to three out of 15. The guard paused two legitimate payments because it could not identify a single open order. A malformed URL failed in both modes. Three invalid extractor replies stayed in the totals, including the wrong-target deletion test. The separate Atlas Paper demo is outside the benchmark.

## Impact and limits

A small business owner can focus on the disputed detail instead of rereading an entire invoice. The prototype demonstrates that workflow with fictional records and mock tools. It does not establish a real-world fraud prevention rate.

Free text is unverified. A compromised registry can defeat the checks. Matching values cannot trace every information flow. A trusted destination may still be wrong for the task. My next priority would be binding each task to a specific recipient and order, then testing how often reviewers approve unsafe holds.

Related work includes [CaMeL from researchers including Google DeepMind](https://arxiv.org/abs/2503.18813).
