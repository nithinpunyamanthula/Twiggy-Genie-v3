"""Build an allowlisted Hugging Face deployment from the current Git commit."""

import subprocess
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
out = root / "runtime" / "space"
out.mkdir(parents=True, exist_ok=True)
paths = ["genie", "public", "data/restaurants.json", "data/dishes.json"]
subprocess.run(
    ["git", "archive", "--format=zip", "--output", str(out / "twiggy.zip"), "HEAD", *paths],
    cwd=root,
    check=True,
)
with ZipFile(out / "twiggy.zip") as archive:
    for entry in archive.namelist():
        if entry.endswith("/") or entry in paths:
            continue
        if not (
            entry.startswith("genie/") and entry.endswith(".py")
            or entry.startswith("public/")
            and entry.endswith((".js", ".css", ".html", ".svg", ".jpg", ".woff2", ".txt"))
        ):
            raise ValueError(f"Unexpected deployment file: {entry}")
    print("Serving bundle", archive.comment.decode(), len(archive.namelist()), "entries")
for name in ("app.py", "README.md", "requirements.txt"):
    data = subprocess.check_output(["git", "show", "HEAD:hosting/space/" + name], cwd=root)
    (out / name).write_bytes(data)
print("Upload only app.py, README.md, requirements.txt and twiggy.zip from", out)
