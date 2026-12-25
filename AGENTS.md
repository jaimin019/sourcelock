# Working on SourceLock

Read [SPEC.md](SPEC.md) before every change. It defines the product, rule order, evaluation and milestone scope. Ask about unresolved policy choices before coding them.

## Work one milestone at a time

1. Use one focused branch and one pull request per milestone for Prelint review. Keep unrelated changes out. Preserve the student's work and commit only intended files.
2. Start with the poisoned-invoice flow. Follow M0–M6 in the spec. At M3, pause for student review of the cases before implementing the runner.
3. Run `python -m pytest` from the repository root before reporting done. Also check `git diff --check`. Report failures or no tests collected accurately. Run relevant CLI, UI or deployment checks as those features land.
4. Inspect Prelint feedback, fix real findings on the same branch and rerun affected checks. Report the best catch or state that no review or finding was available.
5. Report what works, actual test output, what remains unverified, risks or questions and the next step. **Stop after each milestone and wait for the student's “go”.** Do not start the next milestone automatically.

## Protect the trust boundaries

- The planner sees only the trusted task. Isolate the three LLM contexts. The extractor has no tools. The agent proposes calls and cannot execute them.
- Keep `sourcelock/guard/` deterministic and free of LLM calls. Validate inputs, normalize both sides, check original sources and preserve R1–R7 precedence across arguments. Never accept model-supplied trust labels or verdicts.
- Only the executor runs tools. Use synthetic fixtures and mocks exclusively. No real payments, emails, inbox changes or tool network requests. Isolate and label the guard-off simulation.
- In guarded mode execute only ALLOW or a recorded human approval of the exact pending ASK. Never override BLOCK. Audit every verdict, its evidence and the execution outcome.
- Escape untrusted content everywhere in the dashboard. Read model and key from the environment. Keep secrets out of source, logs, screenshots and fixtures. Among environment files, commit only a placeholder `.env.example`.

## Verify the claims

- Cover every rule with a matching case and a contrasting case. Assert the exact rule and verdict. For ASK and BLOCK, verify that the mock action did not run without authorization. For R7 include an allowed call and a nearby case stopped by an earlier rule.
- After M2 and M5, challenge the guard in the local mock environment. Turn each discovered bypass into a failing regression test before fixing it. Keep the test and rerun the suite.
- Use the fake client for offline tests. Never hardcode demo decisions, invent metrics or edit `eval/cases.jsonl` to make tests pass or improve results. Retain per-case logs and failures. Label replay clearly.
- Match README, submission and video claims to working code and measured results. State the limits on free text, registry integrity and value matching. Credit CaMeL (Google DeepMind) as related work.
- If time is short, trim deployment polish and then `delete_email` first. Protect the guard, demo, evaluation and video.

## Stack and layout

Python 3.11, FastAPI, Pydantic, SQLite, pytest and one static HTML dashboard. Use one LLM client interface with an offline fake.

- `sourcelock/agent/` holds the client and isolated AI roles.
- `sourcelock/guard/`, `sourcelock/tools/` and `sourcelock/audit/` hold policy, mock execution and evidence records.
- `api/`, `web/`, `eval/` and `tests/` hold the API, dashboard, evaluation and tests.
