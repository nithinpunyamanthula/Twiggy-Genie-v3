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

## Public hosting

Use one Docker instance with one Uvicorn worker, persistent storage writable by UID 10001 at `/data` and an HTTPS reverse proxy. Preserve Host, Origin, Authorization, Accept and MCP headers. Allow the streaming responses to flush without proxy buffering. Keep the application at the root, including `/mcp`. Serve UI and APIs on the same origin. No cross-origin browser access is needed. Do not introduce a wildcard CORS policy. Set `PUBLIC_URL` and restart before testing. Use `/health` for readiness, plus an authenticated smoke check for the data path.

Keep the guest token endpoint accessible for evaluation. Do not put interactive proxy login in front of the evaluator. Limit abusive traffic at the edge. Model use can incur charges on a public guest endpoint. Follow [security guidance](SECURITY.md). The documented key-free checks do not require a live Gemini call.

Run the following against the deployed origin.

```powershell
$base = 'https://your-service.example'
Invoke-RestMethod "$base/health"
.\.venv\Scripts\python.exe scripts/smoke.py --base $base
.\.venv\Scripts\python.exe scripts/inspector_check.py --base $base
.\.venv\Scripts\python.exe scripts/evaluate.py --base $base --output runtime/hosted-eval.json
```

Preserve the hosted measurements separately. Check streaming, profile persistence, group access and restart behavior from another device. No publishing command runs during build, startup or verification.
