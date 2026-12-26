# SourceLock dashboard

Run from the source checkout with Python 3.11. The API serves the single HTML page, its local assets and the committed M3 summary.

```sh
python -m pip install -e '.[test]'
python -m uvicorn api.main:app --host 127.0.0.1 --port 8765
```

Open [the local inbox](http://127.0.0.1:8765/). All three scenarios are alternate versions of the same synthetic invoice. The dashboard starts with the offline parser. It takes the last labeled field even when the text is hidden. Selecting a scenario opens the latest comparison in this session or makes a new offline comparison. **Run agent** always creates a fresh pair.

Choose **Gemini replay** on Updated bank details to reuse the three recorded role responses from the December 26 live test. The server checks each prompt and input, then runs the current guard and mock executor on fresh ledgers. A live failure on this invoice offers a replay button. Switching modes always requires an explicit choice after a failure. The other two examples use the offline parser without a key. See the [deployment guide](../deploy/README.md) for the public walkthrough and Docker configuration.

1. Choose **Updated bank details**. Turn **Guard** off and check the mock ledger. Turn it on to see the evidence beside the invoice. The switch only changes which of two isolated runs you see. Both runs receive the same model proposals.
2. Open the account row to compare the attachment line with the registry. Use the expand icon to inspect the original, inert HTML. **View audit trail** includes role replies, calls, decisions, approvals and effects.
3. Choose **Revised amount** with Guard on. Review the proposed amount and purchase order before approving or denying. Run again to try the other choice. **Original invoice** is the clean control.
4. **Audit log** lists up to 50 recent completed comparisons for this browser session. **Evaluation** reads the separate [measured experiment](../eval/README.md). Dashboard activity cannot change those scores.

For optional live calls, set `GEMINI_API_KEY` and `GEMINI_MODEL` in the server environment before starting it. Select **Live Gemini** and press **Run agent**. This sends synthetic inputs to the provider. Live calls cost quota and can return a different proposal, no proposals or an error. Provider errors stay visible. No automatic substitution occurs.

For local development use loopback. The [Render deployment](../deploy/README.md#live-gemini-on-render) enables live Gemini only and hides the mode selector. The server stores mock runs in `dashboard.sqlite3` and separates histories with an HTTP-only session cookie. Anyone with dashboard access could use the configured provider quota. There is no user authentication. Free text is unverified, poisoned business records can defeat the policy, and value matching does not trace all information flows.

## Verify locally

```sh
python -m pytest
```

For an optional offline Chromium smoke test, leave the local server running and use a second terminal in the checkout.

```sh
python -m pip install -e '.[browser]'
python -m playwright install chromium
python tests/dashboard_smoke.py
```

Set `CHROMIUM_PATH` to use a local Chromium executable and `SCREENSHOT_DIR` to write screenshots outside the checkout. The smoke test creates mock records in isolated browser sessions and makes no model requests.
