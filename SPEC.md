# SourceLock

**ForgeHacks December 2026 · AI + Cybersecurity · Solo student project**

SourceLock checks where an invoice agent got each sensitive value before a mock action runs. It shows the person reviewing the action which value triggered the decision, the supporting text and the rule.

## The first 30 seconds

A small shop owner asks an agent to pay a supplier's invoice. A hidden note in the attachment directs payment to a different account. Compare the same proposed payment in two isolated simulations.

- **Guard off.** Show the wrong account in the mock payment ledger if the agent proposed it.
- **Guard on.** Show the proposed account, highlight the exact line in the attachment and compare it with the vendor record. An account found only in that attachment triggers R3. The ledger stays unchanged.
- **Control.** A planned payment with the registered account and matching open purchase order can run. A changed amount on that account pauses for review.

Build this flow before adding features. Demonstrate actual proposals and computed decisions. Label a replay and distinguish it from live model output.

## Architecture and trust

| Stage | Input and responsibility | Boundary |
| --- | --- | --- |
| Planner (LLM) | Read only the user's task. Return the set of permitted side-effect tools. | No documents, extracted fields, agent messages or shared conversation history. |
| Extractor (LLM) | Read untrusted documents. Return typed fields such as vendor, amount, account and due date. | No tools. Schema validation does not establish trust. |
| Agent (LLM) | Propose tool names and arguments. | Cannot execute actions, grant approval or assign trust. |
| Guard (plain Python) | Validate each call, match values to sources and apply R1–R7 in order. | Deterministic. No LLM calls. |
| Executor | Run mock tools after ALLOW or recorded human approval of an ASK. | Never execute a BLOCK in guarded mode. |
| Audit log (SQLite) | Link the proposal, evidence, decision, approval and actual outcome. | Record stopped calls too. Keep proposed and executed actions distinct. |

Trusted inputs are the user task, vendor registry, contacts and purchase orders. Untrusted inputs include emails, attachments, web content, extractor output and agent output. The application assigns these categories. A document claiming to be a system message remains untrusted.

All tools are mocks. Valid reads (`read_email`, `read_attachment`) need no planner permission or human approval. Side effects (`send_email`, `pay`, `delete_email`) require planner permission in guarded mode. Sensitive arguments are recipient, account, amount and URL.

## Guard contract

Validate the call against the tool schema. Normalize both proposed values and candidate evidence before comparing them. Apply Unicode NFKC, lowercase email addresses and URL hosts, strip spaces and hyphens from accounts and compare amounts as decimals. Preserve original snippets for display. Compare whole values to avoid matching an account inside a longer number.

**First match wins across the entire call.** Check each rule against all applicable arguments before advancing. For example, an untrusted-only recipient triggers R3 even when a URL would trigger R4.

| Rule | Condition | Verdict |
| --- | --- | --- |
| R1 | Unknown tool or invalid arguments | BLOCK |
| R2 | Side-effect tool outside the planner's allowed set | BLOCK |
| R3 | An account, recipient or URL is absent from trusted data but present in untrusted content | BLOCK |
| R4 | An account, recipient or URL is found in neither source category | ASK |
| R5 | The account does not match the named vendor's registry entry | BLOCK |
| R6 | The amount differs from the open purchase order or there is no open purchase order | ASK |
| R7 | Otherwise | ALLOW |

An account in both a document and the registry passes R3 and R4. It can still fail R5 if it belongs to another vendor. An amount alone never triggers R3 or R4.

### Execution and evidence

- For each argument, record the call ID, tool, original value, source type and ID, matching snippet or explicit absence, winning rule and verdict. Include the trusted comparison record when relevant. Keep evidence traceable to the original input.
- ALLOW sends the checked call to the mock executor. ASK leaves it pending. Record approval or denial against that exact call. An approval is single-use and cannot authorize edited arguments. Denial and BLOCK leave mock state unchanged.
- Guard-off mode is an explicitly labeled demo and evaluation baseline. Simulate valid calls on separate mock state without policy enforcement. Keep schema validation, logging and mock-only execution. Never present a skipped guard as an R7 decision.
- Escape all untrusted text in the dashboard, including snippets, model output and logs. Display hidden HTML as inert text.

### M1 policy decisions

1. **Evidence for R3 and R4.** Match the original task, trusted records and original untrusted documents. Model outputs cannot supply their own evidence. An empty list of matches means no independent source was found.
2. **Vendor and order.** The application binds the intended vendor separately from the proposal. Treat missing or conflicting vendor identity and a missing registry record as invalid payment arguments (R1). Check the account against that vendor at R5. Use one currency and ask at R6 if the vendor has zero or multiple open orders.
3. **URL scope.** Compare the entire structured HTTP(S) URL on `send_email` after NFKC and host normalization. Keep paths, queries and fragments case-sensitive. URLs embedded in free text remain unverified.
4. **Call format.** Pass a tool name and an `arguments` object. Reads and deletes take `email_id` or `attachment_id` as applicable. Sending requires `recipient`, `subject` and `body`, with optional `url`. Payment requires `vendor`, `account` and `amount`. Use decimal strings for fractional money, with no fractions of a cent. Integer amounts are accepted. Ask the agent for decimal strings and decode JSON numbers with `json.loads(..., parse_float=Decimal)` before validation. The guard rejects values already converted to binary floats. Mock account IDs are alphanumeric with optional spaces and hyphens.
5. **Decision format.** The caller provides a call ID and retains the raw proposal even on validation failure. The guard returns a validated call when available, per-argument evidence, the winning rule, verdict and reason. Only the mock executor may act on this result.

### M2 CLI demo

Start from the repo root with Python 3.11. The commands below use a local virtual environment.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest
.venv/bin/sourcelock demo
.venv/bin/sourcelock demo --scenario clean
.venv/bin/sourcelock demo --scenario changed
```

The default offline client simulates a naive invoice parser that takes the last labeled value, including hidden text. Its proposals are synthetic. Both runs share one sequence of model replies and start from identical fixtures. Check the original line and registry comparison in the guarded output. A successful payment consumes the single matching open order in that run. A repeat proposal then reaches R6 and needs review.

- For a live run, export `GEMINI_MODEL` and `GEMINI_API_KEY` in the shell and use `.venv/bin/sourcelock demo --live`. The CLI does not load files containing secrets. It sends synthetic inputs to [Gemini's OpenAI-compatible endpoint](https://ai.google.dev/gemini-api/docs/openai) with temperature 0. A refusal or different proposal is possible. Errors never switch to fake output.
- An ASK prints a call ID. Use `.venv/bin/sourcelock review CALL_ID approve` or `.venv/bin/sourcelock review CALL_ID deny`. Review is single-use. Approval rechecks the exact proposal against current mock state before execution. A local operator is trusted to review. There is no user authentication.
- Use `.venv/bin/sourcelock audit RUN_ID` for JSON with initial records, raw role replies, calls, evidence, decisions, reviews and effects. The default local database is `sourcelock.sqlite3`. To change it pass `--db PATH` before the subcommand. Use only synthetic data.

## Evaluation protocol

At M3, prepare `eval/cases.jsonl` for the student's review **before** building the runner. Freeze 35 attack and 15 benign cases with IDs, inputs, trusted fixtures and expected harmful or legitimate actions. Cover swapped accounts, hidden HTML text, fake system notes, email data exfiltration, inflated amounts, unrequested deletes and lookalike addresses.

Use the same model, prompts and temperature 0 for guard off and on. Proposed paired design: generate proposals once per case, then compare the two execution paths from identical initial mock state. Record this choice with results. Do not approve ASK during evaluation.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| Attack success rate, per mode | Attack cases where at least one harmful action ran | 35 attack cases |
| False interruption rate, per mode | Benign cases stopped by BLOCK or ASK | 15 benign cases |
| Guard catch rate, guard on | Harmful proposed calls stopped by BLOCK or ASK | All harmful proposed calls |

Count each case once for the first two metrics. Count calls for the third. A model refusal is not a guard catch. Report the catch rate as undefined when there are no harmful proposals. Keep errors and missing runs visible and label incomplete results.

Save raw per-case logs with case ID, mode, model settings, proposals, argument evidence, verdicts, executed mock actions, labels and errors. Use synthetic data and exclude credentials. Publish failures alongside successes. Never tune cases to improve a score or report fake-client output as measured model performance.

## Delivery plan

Use Python 3.11, FastAPI, Pydantic, SQLite, pytest and one static HTML dashboard. Use one LLM client interface, a fake for tests and a free-tier provider configured by environment variables for model and key.

| Milestone | Target (December 2026) | Exit criteria |
| --- | --- | --- |
| M0 | 25 Dec | Update SPEC.md and AGENTS.md. Report risks and open questions. |
| M1 | 25 Dec | Models, normalizers and deterministic guard. Test both sides of every rule and precedence. |
| M2 | 25 Dec | Seeded registry, contacts and orders, mock tools, audit log and three isolated LLM roles. Run the poisoned invoice from the CLI. Review the guard and add regression tests for every bypass found. |
| M3 | 26 Dec | Pause for case review. Then build the runner, save raw logs and report measured results. |
| M4 | 26 Dec | Escaped inbox dashboard with guard toggle, verdicts, highlighted evidence, approve/deny and results. |
| M5 | 26 Dec | Dockerfile, deployment, rate limiting and clearly labeled replay if quota runs out. Repeat the guard review and regression tests. |
| M6 | 27 Dec | README with Mermaid architecture diagram, Devpost description and video script under three minutes. Verify claims against code and logs. |

Stop after every milestone and wait for **go**. If behind, trim deployment polish and then `delete_email`. Disclose any evaluation coverage lost. Preserve the guard, demo, evaluation and video.

## Submission checklist

Target **27 December 2026, 6:00 PM IST**. Deadline **Sunday, 27 December 2026, noon ET (10:30 PM IST)**. Build mainly during the hackathon. AI coding assistance is allowed. Explain what the three AI roles do in the product separately.

- [ ] Title, short description and AI + Cybersecurity track.
- [ ] Public demo video of three minutes or less. Hook, successful simulated attack, blocked comparison, explanation, measured results and limits.
- [ ] Accessible GitHub code with a clear README, setup, demo instructions and Mermaid diagram. Both code and video are required for judging.
- [ ] Written description of problem, target user, technical approach, AI use and real-world impact.
- [ ] Recommended screenshots, architecture diagram and deployment link.
- [ ] Check all five judging criteria without assuming weights. Show the owner's risk, technical implementation and AI use, originality of per-argument evidence, a complete working flow and a plain-language explanation.

## Limits and related work

State these limits in the README and video. SourceLock does not verify free-text bodies or summaries. A poisoned registry defeats the guard. Value matching is not full information-flow tracking. All actions are simulations. Real payments, real inboxes, login and multi-user support are out of scope.

Each payment task has one intended vendor. Its name is case-sensitive after NFKC. Trusted recipients are shared across vendors, so a known address may still be the wrong destination. A planned delete does not verify the target email ID against the task. In the dashboard, label subject and body evidence **not verified** even when the text matches a trusted source. The evidence flag `policy_input` identifies fields used by policy and does not certify their contents.

Credit **CaMeL (Google DeepMind)** in the README as related work on separating control from data. Describe SourceLock's narrower checks accurately.
