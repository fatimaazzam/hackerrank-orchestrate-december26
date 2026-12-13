"""Build code.zip after the final run:  python package.py"""
import zipfile
from pathlib import Path

reports = ["evaluation.md", "usage_report.md", "agent_traces.jsonl"]
for name in reports:
    path = Path("code/evaluation") / name
    if not path.exists() or not path.stat().st_size:
        raise SystemExit(f"Missing or empty: {path}. Run the full pipeline first.")

with zipfile.ZipFile("code.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for path in Path("code").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            archive.write(path)
    archive.write("code/README.md", "README.md")
    archive.write("requirements.txt")
    archive.write(".env.example")
    for name in reports:
        archive.write(f"code/evaluation/{name}", f"evaluation/{name}")
print("Wrote code.zip")
