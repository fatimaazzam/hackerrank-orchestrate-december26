
import csv
import json
from pathlib import Path

from code.agent.agent_factory import create_agent
from code.agent.agent_orchestrator import AgentOrchestrator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "dataset"


def load_first_request():
    requests_path = DATASET_PATH / "sample_marketing_requests.csv"

    with requests_path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        request = next(csv.DictReader(file))

    request["budget_usd"] = float(request["budget_usd"])
    request["secondary_limit_pct"] = float(
        request["secondary_limit_pct"]
    )

    contribution = request.get("contribution_per_unit_by_ad")

    request["contribution_per_unit_by_ad"] = (
        json.loads(contribution) if contribution else {}
    )

    return request


def main():
    request = load_first_request()

    # Step 1: Calculate the recommendation using Python.
    orchestrator = AgentOrchestrator(str(DATASET_PATH))
    result = orchestrator.process_request(request)

    recommendation = result["recommendation"]

    # Step 2: Give the calculated recommendation to the LLM.
    agent = create_agent(str(DATASET_PATH))

    user_input = f"""
Analyze this marketing campaign request.

REQUEST:
{json.dumps(request, ensure_ascii=False)}

PYTHON-CALCULATED RECOMMENDATION:
{json.dumps(recommendation, ensure_ascii=False, default=str)}

IMPORTANT RULES:
1. The Python-calculated allocations are authoritative.
2. Do not change, remove, or add allocations.
3. Do not change the unallocated budget.
4. Use the available tools to retrieve creative and A/B test evidence.
5. Base creative recommendations on retrieved evidence.
6. Do not invent evidence or metrics.
7. Explain why each allocation satisfies the campaign constraints.

Return a structured analysis containing:
- The exact allocations received from Python.
- Relevant performance findings.
- Creative recommendations.
- Completed comparisons.
- Evidence supporting the decisions.
- A concise rationale.
"""

    response = agent.run(user_input)

    print("\n=== Python allocations ===")
    print(json.dumps(recommendation, indent=2, ensure_ascii=False))

    print("\n=== LLM analysis ===")
    print(response)


if __name__ == "__main__":
    main()
