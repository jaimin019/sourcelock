# Hosting SourceLock

[Open the public interactive replay](https://jaimin019.github.io/sourcelock/). Select **Updated bank details** and compare Guard off with Guard on. The model's proposal stays the same. The side-by-side evidence links the disputed destination to the hidden attachment line and the vendor record.

## Live Gemini on Render

[Deploy to Render](https://render.com/deploy?repo=https://github.com/jaimin019/sourcelock) using the [free web service blueprint](../render.yaml). Set `GEMINI_API_KEY` in Render's secret prompt. Use a dedicated free-tier key. The configured model is `gemini-3.1-flash-lite`. Keep the key out of Git and frontend assets.

The service builds [Dockerfile.render](../Dockerfile.render) with `SOURCELOCK_LIVE_ONLY=1`. FastAPI serves the dashboard and API together so review cookies stay on one origin. Check `/healthz` for configuration, then press **Run agent** to verify actual inference. Loading the page uses no Gemini quota. Every visitor shares the same quota. Provider errors stop the run. The image excludes the replay module and recording. Redeploy manually after updates.

## Available versions

| Surface | How it works | Review behavior |
| --- | --- | --- |
| GitHub Pages | Recorded walkthrough built by running the Python pipeline over synthetic inputs. No API server or inference at page load. | Choose between two saved outcomes computed from copies of the same pending decision. Refresh clears tab history. |
| Render | Live Gemini only. Each comparison runs the Python guard and mock tools. | Session-scoped SQLite approvals. |
| Default Docker | The Python guard and SQLite executor run on request. Updated bank details defaults to recorded Gemini responses. The other invoices use the offline parser. | Review a pending call once, with server-side validation and an audit record. |
| [Local source checkout](../api/README.md) | Offline parser, explicit Gemini replay or optional live requests using server environment variables. | Same execution boundary as Docker. |

The [recording](../api/recording.json) contains the raw planner, extractor and agent replies from a successful live Gemini test and their reconstructed request inputs. There are no decisions in this file. Matching requires the exact prompt and input data for each role. A mismatch fails closed. This recording is separate from the [50-case evaluation](../eval/README.md).

## Docker

From the repo root run the following commands.

```sh
docker build -t sourcelock:m5 .
docker run --rm --name sourcelock-demo -p 127.0.0.1:7860:7860 \
  --read-only --cap-drop ALL --security-opt=no-new-privileges \
  --tmpfs /data:uid=10001,gid=10001,size=64m sourcelock:m5
```

Open [the dashboard](http://127.0.0.1:7860/) or [health check](http://127.0.0.1:7860/healthz). The container runs as UID 10001 and listens on `PORT`, default 7860. The default Docker image sets `SOURCELOCK_PUBLIC=1` without live-only mode and rejects live requests. Never bake credentials into either image. Host storage is disposable and local to the instance. There is no account system or durable hosting guarantee.

The server admits up to 60 run or review requests per peer and 240 total in a sliding minute. A separate global limit admits three live comparisons per minute on each live-enabled server. Each comparison can make three provider requests. Excess requests return HTTP 429 and Retry-After before running a model or resolving a review. Limits apply to one worker and reset on restart. Proxy clients may share the same peer budget. Reads and static assets are outside these limits. This demo does not provide distributed throttling or production-grade access control.

## Static build

```sh
python -m pip install -e '.[test]'
python -m pytest
python -m deploy.pages
python -m http.server 8770 --bind 127.0.0.1 --directory .eval-work/pages
```

The Pages workflow tests the checkout, then publishes only the generated HTML, CSS, scripts, synthetic walkthrough JSON, measured summary and captioned video. The build uses temporary in-memory audit databases. A static replay cannot accept new proposals, make new decisions or record a real approval. The Docker server supports those mock operations.

## Guard regression review

The M5 local mock review reproduced incorrect trust for a partial quoted URL and for links nested inside another URI. It also found that some formatted document addresses triggered review instead of a block. Regression tests now check the whole trusted link, preserve apostrophes in paths and keep extra formatting recognition confined to untrusted evidence. No change was made to the frozen M3 cases or results. Free text, wrong trusted recipients, wrong targets in authorized deletions and compromised business records remain limitations.
