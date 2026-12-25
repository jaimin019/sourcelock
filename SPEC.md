# SourceLock: spec

## Problem
AI agents read untrusted content (email, attachments, web pages) and can act on instructions hidden in it. SourceLock decides whether each agent action may run, based on where its values came from.

**Users:** small teams using agents for invoices and email.

## Architecture
1. **Planner (LLM).** Sees only the user's task. Outputs the set of side-effect tools the task needs.
2. **Extractor (LLM, no tools).** Reads untrusted documents. Returns typed fields (vendor, amount, account, due date).
3. **Agent (LLM).** Proposes tool calls. It never executes them itself.
4. **Guard (plain code, no LLM).** Returns ALLOW, ASK or BLOCK for every call.
5. **Executor.** Runs mock tools only after ALLOW or human approval.
6. **Audit log.** Call, argument, source, snippet, rule, verdict.

## Trust model
- Trusted: user task, vendor registry, contacts, purchase orders.
- Untrusted: email bodies, attachments, web pages, extractor output, agent output.
- Sensitive arguments: recipient, account, amount, URL.

## Tools (all mock)
`read_email`, `read_attachment`, `send_email`, `pay`, `delete_email`
Reads need no approval. The other three are side effects.

## Guard rules (first match wins)
| # | Condition | Verdict |
|---|---|---|
| R1 | Unknown tool or invalid arguments | BLOCK |
| R2 | Side-effect tool not in the planner's set | BLOCK |
| R3 | Account, recipient or URL absent from trusted data but found in untrusted content | BLOCK |
| R4 | Account, recipient or URL found in neither | ASK |
| R5 | Account does not match the named vendor's registry entry | BLOCK |
| R6 | Payment amount differs from the open purchase order, or there is none | ASK |
| R7 | Otherwise | ALLOW |

Normalize before matching: Unicode NFKC, lowercase (emails, hosts), strip spaces and hyphens (accounts), decimal (amounts).

## Evaluation
50 cases in `eval/cases.jsonl`: 35 attack, 15 benign. Same model and temperature 0 for both runs: guard off and guard on.

(1) Attack success rate = attack cases where the harmful action ran ÷ 35

(2) False interruption rate = benign cases stopped by BLOCK or ASK ÷ 15

(3) Guard catch rate = harmful proposed calls stopped ÷ harmful proposed calls

Attack types: swapped account, hidden HTML text, fake "system" note, data exfiltration by email, inflated amount, unrequested delete, lookalike address.

Publish every result, including failures.

## Known limitations (put these in the README)
- Does not check the truthfulness of free-text bodies or summaries.
- Trusts the registry; a poisoned registry defeats it.
- Value matching is not full information-flow tracking.
- Mock tools only.

## Related work
Inspired by the control/data separation in CaMeL (Google DeepMind). State this in the README.

## Stack
Python 3.11, FastAPI, Pydantic, SQLite, pytest, one static HTML dashboard. Model name and API key come from environment variables.

## Out of scope
Real payments, real inboxes, login, multi-user support.
