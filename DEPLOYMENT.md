# Deployment guide

## Local release checks

1. Use `START.bat` on Windows or `python3 launcher.py --no-browser` from the project directory with Python 3.12. The ZIP includes a prebuilt React app and checked Windows x64 wheels. A source checkout downloads pinned Python packages on first launch.
2. To rebuild the frontend, run `npm.cmd ci` followed by `npm.cmd run build`. Use `npm` on Linux. The recorded build used Node 22.14.0. CI uses Node 24.
3. Run `VERIFY.bat` or `python launcher.py --verify` and review [the recorded evidence](EVALUATION_REPORT.md). The [additional checks](MCP_SETUP.md) cover Inspector and Chrome.
4. With Docker Desktop running, use `docker compose config --quiet` and `docker compose up -d --build --wait`. The default app is [on loopback](http://127.0.0.1:8001). Set `TWIGGY_PORT=8879` to avoid a local conflict. Run `docker compose down` to stop the service while keeping the named volume.

The local image built and became healthy with Compose. A session and populated cart survived a restart. The process runs as UID 10001. Only the two serving JSON files are in the image. See [container evidence](reports/docker.txt).

## Settings

| Setting | Default or purpose |
|---|---|
| PUBLIC_URL | Exact public HTTPS origin without a path. Configures allowed MCP host and origin. Render and Railway origin variables are also read. |
| GEMINI_API_KEY, GEMINI_MODEL | Both blank for key-free operation. Set both only for a supported Gemini function-calling model. Never expose the key to React. |
| TWIGGY_DB | Local runtime database by default. The Docker image uses `/data/twiggy.sqlite3`. |
| PORT | Internal Docker port, default 8001. The local launcher accepts `--port`. |
| TWIGGY_PORT | Host port mapped by Compose, default 8001. |
| ORDER_STEP_SECONDS | 20 seconds between simulation stages. |
| PREVIEW_SECONDS | 300 seconds per approval stage. |
| SESSION_SECONDS | 604800 seconds. |

## Hugging Face Spaces

The [public Space](https://huggingface.co/spaces/nithinpunyamanthula/Twiggy-Genie-v3) runs the [live app](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/) on Gradio 6.34.0, Python 3.12 and [ZeroGPU Free](https://huggingface.co/docs/hub/spaces-zerogpu). It runs one Uvicorn process. The [Space adapter](hosting/space/app.py) reads the platform hostname, adds the Gradio search at `/discover/`, and allows the Space page to frame the app. The commerce and MCP routes use the same code as the Docker image.

To rebuild, commit the reviewed runtime and compiled UI first. Run `python scripts/package_space.py` from the Git checkout. Upload `app.py`, `README.md`, `requirements.txt` and `twiggy.zip` from `runtime/space/` to the Space root. The script takes tracked files from HEAD and embeds that revision in the ZIP comment. No credential, local environment, benchmark cases or database is needed. A GitHub push alone does not change this Space.

The Space has its own dependency file to respect Gradio's MCP extra, which caps Pydantic at 2.12.5. The order simulator uses a temporary private directory. [Free hardware can sleep and storage is temporary](https://huggingface.co/docs/hub/spaces-overview). A restart resets accounts, sessions, invitations and orders. Reload and create a fresh guest if the instance has restarted. Use the Compose volume for durable local history.

### Check the live deployment

Warm the service, then use an environment with the app dependencies and [Inspector prerequisites](MCP_SETUP.md). These commands create synthetic accounts and simulated orders. The hosted integration suite waits for the full delivery lifecycle.

```powershell
$base = 'https://nithinpunyamanthula-twiggy-genie-v3.hf.space'
Invoke-RestMethod "$base/health"
$py = '.\.venv\Scripts\python.exe'
& $py scripts/smoke.py --base $base
& $py scripts/inspector_check.py --base $base --output runtime/hosted-inspector.json
& $py scripts/hosted_checks.py --base $base
& $py scripts/check_discovery.py --base $base --output runtime/hosted-discovery.json
& $py scripts/evaluate.py --base $base --output runtime/hosted-eval.json
& $py scripts/availability_eval.py --base $base --strict runtime/hosted-eval.json --output runtime/hosted-availability.json
& $py scripts/recovery.py --base $base --eval runtime/hosted-eval.json --output runtime/hosted-recovery.json
```

### Verify menu retrieval

The Gradio interface exposes `/discover` and `/discover_cpu` under `/discover/gradio_api/call/`. Both accept a description, city, diet, list of excluded tags and per-dish rupee limit, in that order. The first line of each successful response identifies the scoring backend. `scripts/check_discovery.py` checks named dishes, descriptive terms, duplicate portions, exclusions, prices, empty results and parity between the two routes. It calls the public Space using HTTP only.

For an offline device test, use an environment with PyTorch, Transformers, the pinned model snapshot and the core app requirements available. Run `python scripts/check_discovery.py --output runtime/local-discovery.json`. This simulates a GPU timeout and scores on the real CPU model. The normal test suite uses fake scores and does not require model weights.

## Self-hosting with persistent storage

Use one Docker instance with one Uvicorn worker, persistent storage writable by UID 10001 at `/data` and an HTTPS reverse proxy. Preserve Host, Origin, Authorization, Accept and MCP headers. Allow the streaming responses to flush without proxy buffering. Keep the application at the root, including `/mcp`. Serve UI and APIs on the same origin. No cross-origin browser access is needed. Do not introduce a wildcard CORS policy. Set `PUBLIC_URL` and restart before testing. Use `/health` for readiness, plus an authenticated smoke check for the data path.

Keep the guest token endpoint accessible for evaluation. Do not put interactive proxy login in front of the evaluator. Limit abusive traffic at the edge. Model use can incur charges on a public guest endpoint. Follow [security guidance](SECURITY.md). The documented key-free checks do not require a live Gemini call.
