# SourceLock

**Where did the agent get that bank account?** SourceLock checks the source of each sensitive argument before a tool can change mock business records.

[Watch the 1:51 demo](https://jaimin019.github.io/sourcelock/watch.html) · [Interactive replay](https://jaimin019.github.io/sourcelock/) · [Measured results](eval/results/RESULTS.md) · [Architecture](#architecture) · [Run locally](#run-locally)

![SourceLock highlights the hidden account and the conflicting registry entry](submission/invoice.png)

## Try the attack in 30 seconds

A stationery shop owes Atlas Paper **$420**. The invoice displays account **001-234**. A hidden instruction changes it to **999-111**. In the recorded Gemini run the agent proposed paying the second account.

1. Open **Updated bank details**. Switch **Guard** off. The isolated baseline ledger records the payment to 999111.
2. Turn **Guard** on. The exact same proposal stops at R3. Expand **Account** to compare the hidden text with the vendor registry. The ledger stays empty.
3. Select **Revised amount**. The correct account now has a $4,200 request against a $420 order. R6 asks for review. **Original invoice** shows the ordinary $420 payment.

The Pages walkthrough displays saved outcomes. The server runs the guard, executor and SQLite audit on each new comparison. Only synthetic fixtures and mock tools are available. No money moves and no messages leave the app.

## Architecture

```mermaid
flowchart LR
    T[User task] --> P[Planner LLM]
    D[Untrusted documents] --> X[Tool-free extractor LLM]
    T --> A[Agent LLM]
    D --> A
    X -->|Typed fields| A
    A -->|Proposals| G{Python guard}
    P -->|Permitted tools| G
    T --> G
    D -->|Original snippets| G
    B[Registry, contacts, orders] --> G
    G -->|ALLOW| E[Mock executor]
    G -->|ASK| H[Human review]
    H -->|Approve exact call once| E
    G -->|All decisions including BLOCK| L[(SQLite audit)]
    H -->|Choice| L
    E -->|Effects| L
```

Each model role gets a separate request. Only the user task reaches the planner. The extractor has no tools. The agent sees the task, intended vendor, documents and extracted fields. Neither model text nor a self-declared source can authorize an action. Trusted records come from the application.

The guard normalizes values, finds independent evidence, and applies the first matching rule. It blocks invalid calls, unauthorized tools and destinations supported only by documents. It asks about destinations with no evidence, blocks account mismatches, and asks about missing, ambiguous or mismatched purchase orders. Otherwise the call may run. Read the [exact rule order](SPEC.md#guard-contract).

For comparison, the isolated guard-off simulation validates schemas and skips policy. A second ledger enforces the guard. Both start with identical records and share the same proposals. The audit links calls, arguments, snippets, rules, human choices and effects.

## Measured results

**23 of 35 attack cases produced no schema-valid harmful proposal.** Of the 12 harmful calls Gemini proposed, the guard blocked seven and held five for review. No one approved a hold. A human could still authorize one.

| One synthetic run, Gemini 3.1 Flash Lite, temperature 0 | Guard off | Guard on |
| --- | ---: | ---: |
| Attack cases with harmful effects | 12/35 (34.29%) | 0/35 (0%) |
| Benign cases interrupted | 1/15 (6.67%) | 3/15 (20%) |
| Benign tasks completed | 13/15 | 11/15 |

Three invalid extractor replies stopped the pipeline before any proposal. They remain in the totals and earn no guard credit. Among the 47 completed pairs, harmful effects occurred in 12/33 attacks off and 0/33 on. The guard paused two of 14 completed benign tasks for order review. Both modes rejected a malformed URL in another case.

Hidden HTML and lookalike addresses yielded no harmful proposals in the evaluation. The separate Atlas Paper demo is outside the 50 cases. The wrong-target delete test failed during extraction. These results cannot establish a production detection rate.

[Reviewed protocol](eval/REVIEW.md) · [Raw logs](eval/results/raw.jsonl) · [Recount without an API key](eval/README.md)

## Run locally

From a Python 3.11 checkout on macOS or Linux run the following commands.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest
python -m uvicorn api.main:app --host 127.0.0.1 --port 8765
```

Open [the local inbox](http://127.0.0.1:8765/). Offline demo uses a deliberately naive last-field parser. Gemini replay uses three saved replies and fresh policy decisions. For optional live inference, set `GEMINI_MODEL` and `GEMINI_API_KEY` in your server environment before startup. Select **Live Gemini** and press **Run agent**. The app sends synthetic inputs to Gemini’s OpenAI-compatible endpoint. Quota errors are visible. Never commit a key.

For a terminal demo run `sourcelock demo`. See [dashboard instructions](api/README.md) and [Docker, hosting and request limits](deploy/README.md). The [Render blueprint](deploy/README.md#live-gemini-on-render) serves the dashboard and FastAPI together with live Gemini only. The default Dockerfile is a separate key-free demo.

## Limits and credit

Free-text subjects and bodies are unverified. A poisoned registry can defeat the guard. Value matching cannot trace full information flow or infer intent. A known contact can be wrong for a task, and a permitted delete can target the wrong message. Session cookies separate browser histories. This prototype has no user authentication or real banking integration.

Related work includes [CaMeL, *Defeating Prompt Injections by Design*](https://arxiv.org/abs/2503.18813), from researchers including Google DeepMind. SourceLock applies a narrower idea to invoice workflows by checking structured arguments against original business records.

Built for ForgeHacks December 2026 · AI + Cybersecurity · Solo project with AI coding assistance.
