"""Run the full pipeline, saving each finished case so it can be resumed.

Run: python resume.py   (no changes to code/ are needed)
"""
import csv
import json
import re
from pathlib import Path

import code.evaluation.main as app

SAVED = Path("resume_checkpoint.jsonl")
FOLDER = Path("code/evaluation")
USAGE = ("calls", "input_tokens", "output_tokens")


def save(row, trace, used):
    with SAVED.open("a", encoding="utf-8") as file:
        record = {"row": row, "trace": trace, "usage": used}
        file.write(json.dumps(record, default=str) + "\n")


def seed():
    """Reuse the good rows of an earlier run that reached the end."""
    traces = FOLDER / "agent_traces.jsonl"
    report = FOLDER / "usage_report.md"
    if SAVED.exists() or not all(
        p.exists() for p in (traces, report, app.OUTPUT_FILE)
    ):
        return
    text = report.read_text(encoding="utf-8")
    found = [re.search(rf"\| {name} \| (\d+) \|", text)
             for name in ("Model calls", "Input tokens", "Output tokens")]
    if not all(found):
        return
    with app.OUTPUT_FILE.open(encoding="utf-8", newline="") as file:
        rows = {r["case_id"]: r for r in csv.DictReader(file)}
    used = {k: int(m.group(1)) for k, m in zip(USAGE, found)}
    for line in traces.read_text(encoding="utf-8").splitlines():
        trace = json.loads(line)
        if trace.get("llm_analysis_ok") and trace["case_id"] in rows:
            save(rows[trace["case_id"]], trace, used)
            used = dict.fromkeys(USAGE, 0)


seed()
done = {}
if SAVED.exists():
    for line in SAVED.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        done[record["row"]["case_id"]] = record
print(f"{len(done)} cases already saved.")

original = app.process_request
failed_in_a_row = 0


def process_with_resume(**kwargs):
    global failed_in_a_row
    case_id = kwargs["request"]["case_id"]
    llm = kwargs["agent"].llm_service
    traces, failures = kwargs["traces"], kwargs["llm_failures"]

    if case_id in done:
        record = done[case_id]
        for key in USAGE:
            setattr(llm, key, getattr(llm, key) + record["usage"][key])
        traces.append(record["trace"])
        return record["row"]

    before = {k: getattr(llm, k) for k in USAGE}
    failed_before = len(failures)
    row = original(**kwargs)

    if len(failures) == failed_before:
        failed_in_a_row = 0
        save(row, traces[-1], {k: getattr(llm, k) - before[k] for k in USAGE})
    else:
        failed_in_a_row += 1
        if failed_in_a_row == 3:
            raise SystemExit(
                "3 failures in a row. Check your credit, then run again."
            )
    return row


app.process_request = process_with_resume
app.main()
