"""Run the pinned Inspector CLI on a disposable guest. Never persist the token."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import httpx


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8001")
    p.add_argument("--output", type=Path, default=Path("runtime/inspector.json"))
    args = p.parse_args()
    modules = Path("runtime/checks/node_modules").resolve()
    node = modules / "node/bin" / ("node.exe" if os.name == "nt" else "node")
    root = modules / "@modelcontextprotocol/inspector"
    cli = root / "clients/launcher/build/index.js"
    version = json.loads((root / "package.json").read_text("utf8"))["version"]
    with (
        tempfile.TemporaryDirectory() as tmp,
        httpx.Client(base_url=args.base, trust_env=False) as h,
    ):
        token = (
            h.post(
                "/api/eval/token",
                json={
                    "city": "Bengaluru",
                    "diet": "veg",
                    "allergens": ["peanut"],
                    "budget": 500,
                },
            )
            .raise_for_status()
            .json()["token"]
        )
        h.headers["Authorization"] = "Bearer " + token
        try:
            config = Path(tmp) / "client.json"
            config.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "twiggy": {
                                "type": "http",
                                "url": args.base.rstrip("/") + "/mcp",
                                "headers": {"Authorization": "Bearer " + token},
                            }
                        }
                    }
                ),
                encoding="utf8",
            )

            def invoke(*params):
                proc = subprocess.run(
                    [
                        str(node),
                        str(cli),
                        "--cli",
                        "--config",
                        str(config),
                        "--server",
                        "twiggy",
                        "--method",
                        *params,
                    ],
                    capture_output=True,
                    encoding="utf8",
                    timeout=70,
                    env={
                        **os.environ,
                        "PATH": str(node.parent) + os.pathsep + os.environ["PATH"],
                    },
                )
                if proc.returncode or token in proc.stdout:
                    raise RuntimeError(
                        "Inspector call failed or contained credentials. Check the URL and local installation."
                    )
                return json.loads(proc.stdout)

            tools = invoke("tools/list")
            assert len(tools["tools"]) == 8 and all(
                x["inputSchema"] and x["outputSchema"] for x in tools["tools"]
            )
            add = invoke(
                "tools/call",
                "--tool-name",
                "add_to_cart",
                "--tool-arg",
                "dish_id=D0001",
            )
            assert h.get("/api/cart").json()["cart"]["items"][0]["id"] == "D0001"
            args.output.parent.mkdir(exist_ok=True, parents=True)
            args.output.write_text(
                json.dumps(
                    {
                        "client": "@modelcontextprotocol/inspector "
                        + version
                        + " (CLI)",
                        "transport": "Streamable HTTP, bearer, /mcp",
                        "tools_list": tools,
                        "add_to_cart_D0001": add,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf8",
            )
            print(
                "Inspector",
                version,
                "listed 8 typed tools. D0001 addition confirmed via Commerce API.",
            )
        finally:
            h.post("/api/auth/logout").raise_for_status()


if __name__ == "__main__":
    main()
