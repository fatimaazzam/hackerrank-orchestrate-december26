import csv
import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_FILE = ROOT_DIR / "output.csv"
REQUEST_FILE = ROOT_DIR / "dataset" / "marketing_requests.csv"
REPORT_FILE = (
    ROOT_DIR
    / "code"
    / "evaluation"
    / "representative_case_validation.csv"
)

EXPECTED_CASES = {
    "case_36": {
        "objective": "net_value",
        "allocations": {
            ("ad_09", "scope_1379"): 125.0,
        },
        "unallocated": 0.0,
        "evidence": (
            "delivery_2372, delivery_2373; "
            "signed contributions $22 and $25; "
            "net values $4819.36 and $4259.36"
        ),
    },
    "case_37": {
        "objective": "cost_per_outcome",
        "allocations": {
            ("ad_98", "scope_656"): 35.0,
            ("ad_98", "scope_655"): 65.0,
        },
        "unallocated": 30.0,
        "evidence": (
            "delivery_1314, delivery_1315, delivery_1316; "
            "verified delivery-level outcomes and secondary rates"
        ),
    },
    "case_54": {
        "objective": "max_confirmed_outcomes",
        "allocations": {
            ("ad_41", "scope_336"): 150.0,
        },
        "unallocated": 10.0,
        "evidence": (
            "ad-limit_713 and ad-limit_715; "
            "delivery_825 and delivery_826; "
            "outcome-report_1654 and outcome-report_1653; "
            "one indivisible block allowed"
        ),
    },
}


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def normalize_allocations(raw):
    allocations = json.loads(raw)

    return {
        (
            item["ad_variant_id"],
            item["scope"]["scope_id"],
        ): round(float(item["allocation_usd"]), 2)
        for item in allocations
    }


def format_allocations(allocations):
    return "; ".join(
        "{} / {}: ${:.2f}".format(ad, scope, amount)
        for (ad, scope), amount in sorted(allocations.items())
    )


def main():
    requests = {
        row["case_id"]: row
        for row in load_csv(REQUEST_FILE)
    }

    outputs = {
        row["case_id"]: row
        for row in load_csv(OUTPUT_FILE)
    }

    report = []

    for case_id, expected in EXPECTED_CASES.items():
        request = requests.get(case_id)
        output = outputs.get(case_id)

        if request is None or output is None:
            report.append({
                "case_id": case_id,
                "objective": expected["objective"],
                "status": "FAIL",
                "expected_allocations": format_allocations(
                    expected["allocations"]
                ),
                "actual_allocations": "Missing case",
                "expected_unallocated_usd": expected["unallocated"],
                "actual_unallocated_usd": "",
                "evidence": expected["evidence"],
                "result": "Request or generated output row is missing.",
            })
            continue

        actual_allocations = normalize_allocations(
            output["allocations_json"]
        )

        actual_unallocated = round(
            float(output["unallocated_budget_usd"]), 2
        )

        objective_matches = (
            request["objective"] == expected["objective"]
        )
        allocations_match = (
            actual_allocations == expected["allocations"]
        )
        unallocated_matches = (
            actual_unallocated == expected["unallocated"]
        )

        passed = (
            objective_matches
            and allocations_match
            and unallocated_matches
        )

        reasons = []

        if not objective_matches:
            reasons.append("Objective mismatch")

        if not allocations_match:
            reasons.append("Allocation mismatch")

        if not unallocated_matches:
            reasons.append("Unallocated budget mismatch")

        report.append({
            "case_id": case_id,
            "objective": expected["objective"],
            "status": "PASS" if passed else "FAIL",
            "expected_allocations": format_allocations(
                expected["allocations"]
            ),
            "actual_allocations": format_allocations(
                actual_allocations
            ),
            "expected_unallocated_usd": expected["unallocated"],
            "actual_unallocated_usd": actual_unallocated,
            "evidence": expected["evidence"],
            "result": "; ".join(reasons) if reasons else "All checks passed.",
        })

    fieldnames = list(report[0].keys())

    with open(REPORT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(report)

    print("Representative case validation")
    print("=" * 35)

    for row in report:
        print(
            "{}: {} | {}".format(
                row["case_id"],
                row["status"],
                row["result"],
            )
        )

    print("\nReport generated:", REPORT_FILE)


if __name__ == "__main__":
    main()
