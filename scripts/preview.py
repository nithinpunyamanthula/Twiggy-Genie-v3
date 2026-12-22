"""Local UI preview. The production app and Windows launcher use the same ASGI entry."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)

parser = argparse.ArgumentParser()
parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8001")))
args, _ = parser.parse_known_args()
port = args.port
python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if not python.exists():
    python = Path(sys.executable)
raise SystemExit(
    subprocess.call(
        [
            str(python),
            "-m",
            "uvicorn",
            "genie.main:app",
            "--port",
            str(port),
            "--host",
            args.host,
            "--no-access-log",
        ]
    )
)
