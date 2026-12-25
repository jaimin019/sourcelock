# AGENTS.md

Read SPEC.md before any change. It is the source of truth.

## Rules
- The guard is deterministic. Never call an LLM inside `sourcelock/guard/`.
- The planner never receives untrusted content.
- The extractor has no tools.
- All tools are mocks. No real network side effects.
- Never hardcode demo answers or evaluation results.
- Do not edit `eval/cases.jsonl` to make tests pass.
- Secrets come from environment variables. Commit `.env.example` only.
- Every guard rule has at least one passing and one blocking test.
- One feature per branch and pull request. Keep diffs small.
- Run `pytest` before saying a task is done.
- If the spec is ambiguous, ask before coding.

## Layout
sourcelock/{agent,guard,tools,audit}/ , api/ , web/ , eval/ , tests/
