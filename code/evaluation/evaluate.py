"""Check every row of output.csv and write evaluation.md.

Run: python -m code.evaluation.evaluate
"""
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from code.agent.agent_orchestrator import AgentOrchestrator
from code.evaluation.main import DATASET_DIR, OUTPUT_FILE, load_requests

OPERATORS = {"<=": float.__le__, "<": float.__lt__,
             ">=": float.__ge__, ">": float.__gt__}


def check(request, row, result):
    fails, reviews = [], []
    allocations = json.loads(row["allocations_json"])
    spent = sum(a["allocation_usd"] for a in allocations)
    budget = float(request["budget_usd"])
    if spent > budget + 0.01:
        fails.append("over budget")
    if abs(spent + float(row["unallocated_budget_usd"]) - budget) > 0.01:
        fails.append("budget does not reconcile")

    candidates = {(c["ad_id"], c["scope_id"]): c for c in result["candidates"]}
    by_scope = defaultdict(float)
    evidence = {e["source_id"] for e in json.loads(row["evidence_refs_json"])}
    for a in allocations:
        key = (a["ad_variant_id"], a["scope"]["scope_id"])
        amount = a["allocation_usd"]
        c = candidates.get(key)
        if c is None:
            fails.append(f"{key} is not an eligible client ad and scope")
            continue
        by_scope[key[1]] += amount
        limits = c["constraints"]
        cost = c["metrics"]["cost_per_outcome"]
        if (limits["ad_max_spend_usd"] is not None
                and amount > limits["ad_max_spend_usd"] + 0.01):
            fails.append(f"{key} exceeds ad cap")
        if (limits["remaining_capacity"] is not None and cost
                and amount > limits["remaining_capacity"] * cost + 0.01):
            fails.append(f"{key} exceeds capacity")
        rate = c["metrics"]["secondary_rate_pct"]
        if rate is None or not OPERATORS[request["secondary_operator"]](
                float(rate), float(request["secondary_limit_pct"])):
            fails.append(f"{key} lacks a passing secondary rate")
        delivered = {d["delivery_id"] for d in
                     result["deliveries_by_ad_scope"][key[0]][key[1]]}
        if not delivered & evidence:
            fails.append(f"{key} has no delivery evidence cited")

    for scope in result["eligible_scopes"]:
        cap = scope.get("max_spend_usd")
        if cap is not None and by_scope[scope["scope_id"]] > cap + 0.01:
            fails.append(f"{scope['scope_id']} exceeds scope cap")

    question = request.get("question", "")
    if not allocations:
        reviews.append("nothing funded; confirm no option is eligible")
    if (re.search(r"A/B|\btest\b|comparison", question, re.I)
            and json.loads(row["comparisons_json"]) == []):
        reviews.append("question mentions a test or comparison; none reported")
    if (re.search(r"creative|opening|headline|\bedit\b|brief", question, re.I)
            and json.loads(row["creative_recommendations_json"]) == []):
        reviews.append("question mentions creative; no recommendation")
    return fails, reviews


def main():
    orchestrator = AgentOrchestrator(str(DATASET_DIR))
    with OUTPUT_FILE.open(encoding="utf-8", newline="") as file:
        rows = {r["case_id"]: r for r in csv.DictReader(file)}

    lines, totals = [], Counter()
    for request in load_requests(DATASET_DIR / "marketing_requests.csv"):
        case_id = request["case_id"]
        if case_id not in rows:
            verdict, reason = "FAIL", "missing from output.csv"
        else:
            fails, reviews = check(request, rows[case_id],
                                   orchestrator.process_request(request))
            verdict = "FAIL" if fails else "REVIEW" if reviews else "PASS"
            reason = "; ".join(fails + reviews) or "all automated checks passed"
        totals[verdict] += 1
        lines.append(f"| {case_id} | {verdict} | {reason} |")

    header = f"""# Evaluation

Verdicts: {dict(totals)}

Steps per case: retrieve eligible scopes and evidence at `as_of`; reconcile the
budget; check scope, ad and capacity caps; check the secondary limit; check that
delivery evidence is cited; flag requested tests or creative advice left empty.

Limits: these checks reuse the agent's retrieval and metric code, and do not
judge whether written claims are correct. PASS is not a correctness guarantee.

| case_id | verdict | reason and relevant steps |
|---|---|---|
"""
    Path(__file__).with_name("evaluation.md").write_text(
        header + "\n".join(lines) + "\n", encoding="utf-8")
    print(dict(totals))


if __name__ == "__main__":
    main()
