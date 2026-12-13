
import csv
import json
from pathlib import Path

from code.agent.agent_orchestrator import AgentOrchestrator
from code.output.output_builder import OutputBuilder


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "dataset"


def load_first_request():
    requests_path = DATASET_PATH / "sample_marketing_requests.csv"

    with requests_path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        reader = csv.DictReader(file)
        request = next(reader)

    request["budget_usd"] = float(request["budget_usd"])
    request["secondary_limit_pct"] = float(
        request["secondary_limit_pct"]
    )

    contribution = request.get("contribution_per_unit_by_ad")

    if contribution:
        request["contribution_per_unit_by_ad"] = json.loads(
            contribution
        )
    else:
        request["contribution_per_unit_by_ad"] = {}

    return request


def load_sample_output(case_id):
    sample_path = DATASET_PATH / "sample_output.csv"

    with sample_path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["case_id"] == case_id:
                return row

    raise ValueError(
        "Sample output not found for {}".format(case_id)
    )


def normalize_json_list(value):
    if isinstance(value, str):
        value = json.loads(value)

    if not isinstance(value, list):
        raise ValueError("Expected a JSON array.")

    return value


def normalize_allocations(value):
    allocations = normalize_json_list(value)

    return sorted(
        allocations,
        key=lambda item: (
            item["ad_variant_id"],
            item["scope"]["scope_id"],
        ),
    )


def normalize_decision_metrics(value):
    metrics = normalize_json_list(value)

    return sorted(
        metrics,
        key=lambda item: (
            item["ad_variant_id"],
            item["scope"]["scope_id"],
        ),
    )


def compare_output_with_sample(actual, expected):
    checks = []

    actual_allocations = normalize_allocations(
        actual["allocations_json"]
    )
    expected_allocations = normalize_allocations(
        expected["allocations_json"]
    )

    checks.append((
        "Allocations",
        actual_allocations == expected_allocations,
    ))

    actual_budget = float(actual["unallocated_budget_usd"])
    expected_budget = float(expected["unallocated_budget_usd"])

    checks.append((
        "Unallocated budget",
        abs(actual_budget - expected_budget) < 0.001,
    ))

    actual_metrics = normalize_decision_metrics(
        actual["decision_metrics_json"]
    )
    expected_metrics = normalize_decision_metrics(
        expected["decision_metrics_json"]
    )

    checks.append((
        "Decision metrics",
        actual_metrics == expected_metrics,
    ))

    print("\n=== Sample output comparison ===")

    for name, passed in checks:
        status = "PASSED" if passed else "FAILED"
        print("{}: {}".format(name, status))

    return all(passed for _, passed in checks)


def main():
    request = load_first_request()

    orchestrator = AgentOrchestrator(
        dataset_path=str(DATASET_PATH)
    )

    result = orchestrator.process_request(request)

    print("\n=== Deterministic recommendation ===")
    print(json.dumps(
        result["recommendation"],
        indent=2,
        ensure_ascii=False,
        default=str,
    ))

    output_builder = OutputBuilder()

    actual_row = output_builder.build_row(
        request=request,
        result=result,
    )

    print("\n=== Generated output row ===")
    print(json.dumps(
        actual_row,
        indent=2,
        ensure_ascii=False,
    ))

    expected_row = load_sample_output(request["case_id"])

    passed = compare_output_with_sample(
        actual=actual_row,
        expected=expected_row,
    )

    if not passed:
        raise AssertionError(
            "Generated output does not match the sample output."
        )

    print("\nCASE_01 OUTPUT BUILDER TEST: PASSED")

    print(
        "\nNote: Creative recommendations and comparisons are not "
        "compared because this test does not provide LLM analysis."
    )


if __name__ == "__main__":
    main()
