"""Install an isolated environment once, then run or verify the project."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import socket
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LOCK = ROOT / "requirements.lock"


def check_wheels(folder):
    for row in (folder / "SHA256SUMS").read_text("utf-8").splitlines():
        expected, name = row.split()
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(
                f"Dependency check failed for {name}. Extract the ZIP again."
            )


def setup():
    if not (3, 11) <= sys.version_info[:2] <= (3, 14):
        raise SystemExit("Use Python 3.11 to 3.14. 64-bit Python 3.12 is recommended.")
    if not PY.is_file():
        print("Creating .venv ...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)
    version = subprocess.check_output(
        [str(PY), "-c", "import sys;print(sys.implementation.cache_tag)"], text=True
    ).strip()
    stamp = ENV / ".twiggy-deps"
    want = version + ":" + hashlib.sha256(LOCK.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text() == want:
        return
    pip = [str(PY), "-m", "pip", "--disable-pip-version-check"]
    flags = []
    folder = ROOT / "offline" / "win-amd64-312"
    if (
        os.name == "nt"
        and version == "cpython-312"
        and platform.machine().lower() in ("amd64", "x86_64")
        and folder.is_dir()
    ):
        check_wheels(folder)
        print("Installing the bundled Windows packages ...", flush=True)
        flags = ["--no-index", "--find-links", str(folder)]
    else:
        print(
            "Installing packages from PyPI. Internet is needed on the first run.",
            flush=True,
        )
    subprocess.run(pip + ["install", *flags, "-r", str(LOCK)], check=True)
    subprocess.run(pip + ["check"], check=True)
    stamp.write_text(want)


def choose_port(first):
    for port in range(first, min(65536, first + 50)):
        try:
            with socket.socket() as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            pass
    raise SystemExit("No free port. Try python launcher.py --port 9100")


def start(args, env):
    port = choose_port(args.port)
    url = f"http://127.0.0.1:{port}"
    print(
        f"\nTwiggy Genie  {url}\nMCP endpoint  {url}/mcp\nPress Ctrl+C to stop.\n",
        flush=True,
    )
    proc = subprocess.Popen(
        [
            str(PY),
            "-m",
            "uvicorn",
            "genie.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
        ],
        env=env,
    )
    try:
        opener = build_opener(ProxyHandler({}))
        for _ in range(240):
            if proc.poll() is not None:
                raise SystemExit("Server stopped during startup.")
            try:
                with opener.open(url + "/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.25)
        else:
            raise SystemExit("Startup timed out. Check the console above.")
        if args.verify:
            for cmd in (
                ["scripts/audit_twiggy.py", "data"],
                ["scripts/inventory.py"],
                ["scripts/smoke.py", "--base", url],
                [
                    "scripts/evaluate.py",
                    "--base",
                    url,
                    "--output",
                    "runtime/latest-eval.json",
                ],
                ["scripts/recovery.py", "--base", url],
                ["scripts/availability_eval.py", "--base", url],
            ):
                subprocess.run([str(PY), *cmd], env=env, check=True)
            print(
                "Verification finished. Read runtime/latest-eval.json for misses and measurements."
            )
            return 0
        if not args.no_browser:
            webbrowser.open(url)
        return proc.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=8001, type=int, choices=None)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be in 1..65535")
    setup()
    env = dict(os.environ, PYTHONUTF8="1")
    if args.verify:
        env.update(
            GEMINI_API_KEY="",
            GEMINI_MODEL="",
            ORDER_STEP_SECONDS="20",
            PREVIEW_SECONDS="300",
            SESSION_SECONDS="604800",
        )
        with TemporaryDirectory() as tmp:
            env["TWIGGY_DB"] = str(Path(tmp) / "verify.sqlite3")
            subprocess.run(
                [str(PY), "-m", "unittest", "discover", "-v"], env=env, check=True
            )
            return start(args, env)
    return start(args, env)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print("A setup or verification step failed. See the error above.")
        raise SystemExit(exc.returncode)
