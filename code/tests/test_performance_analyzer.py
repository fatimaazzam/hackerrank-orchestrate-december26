
from code.data.data_repository import DataRepository
from code.analysis.performance_analyzer import PerformanceAnalyzer


# ==========================================
# Initialize components
# ==========================================

repository = DataRepository("dataset")
analyzer = PerformanceAnalyzer()

case_id = "case_36"
as_of = "2026-12-16"

success_event = "net_fulfilled_featured_apple_unit"
secondary_metric = "late_gift_fulfillment_rate"

contribution_terms = {
    "ad_09": 22,
    "ad_11": 25
}


# ==========================================
# Retrieve eligible scopes
# ==========================================

scopes = repository.get_eligible_scopes(case_id)

scope_ids = [
    scope["scope_id"]
    for scope in scopes
]

assert scope_ids, "No eligible scopes found."


# ==========================================
# Test PerformanceAnalyzer with real data
# ==========================================

results = {}

for ad_id, contribution in contribution_terms.items():

    deliveries = repository.get_ad_deliveries(
        ad_id=ad_id,
        scope_ids=scope_ids,
        as_of=as_of
    )

    delivery_ids = [
        delivery["delivery_id"]
        for delivery in deliveries
    ]

    outcomes = repository.get_delivery_outcomes(
        delivery_ids=delivery_ids,
        as_of=as_of
    )

    secondary_reports = repository.get_delivery_secondary_reports(
        delivery_ids=delivery_ids,
        as_of=as_of
    )

    print(f"\nSecondary reports for {ad_id}:")

    for report in secondary_reports:
        print(report)

    metrics = analyzer.calculate_metrics(
        deliveries=deliveries,
        outcomes=outcomes,
        secondary_reports=secondary_reports,
        success_event=success_event,
        secondary_metric=secondary_metric,
        contribution_per_unit=contribution,
        as_of=as_of
    )

    projection = analyzer.project_metrics(
        historical_metrics=metrics,
        budget=125
    )

    results[ad_id] = {
        "metrics": metrics,
        "projection": projection
    }

    print(f"\nResults for {ad_id}:")
    print("Deliveries:", len(deliveries))
    print("Outcomes:", len(outcomes))
    print("Secondary reports:", len(secondary_reports))

    print("\nHistorical metrics:")
    print(metrics)

    print("\nProjected metrics:")
    print(projection)


# ==========================================
# Validate actual dataset results
# ==========================================

assert results["ad_09"]["metrics"]["reported_units"] == 280
assert results["ad_09"]["metrics"]["total_spend"] == 1340.64
assert results["ad_09"]["metrics"]["confirmed_units"] == 280
assert results["ad_09"]["metrics"]["pending_units"] == 0

assert results["ad_11"]["metrics"]["reported_units"] == 224
assert results["ad_11"]["metrics"]["total_spend"] == 1340.64
assert results["ad_11"]["metrics"]["confirmed_units"] == 224
assert results["ad_11"]["metrics"]["pending_units"] == 0

assert results["ad_09"]["metrics"]["secondary_report_count"] == 1
assert results["ad_09"]["metrics"]["pending_secondary_report_count"] == 0
assert results["ad_09"]["metrics"]["secondary_rate_pct"] < 6

assert results["ad_11"]["metrics"]["secondary_report_count"] == 1
assert results["ad_11"]["metrics"]["pending_secondary_report_count"] == 0
assert results["ad_11"]["metrics"]["secondary_rate_pct"] < 6


# ==========================================
# Test confirmed outcome calculation
# ==========================================

confirmed_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[
        {
            "delivery_id": "delivery_test_1",
            "event": success_event,
            "stage": "outcome",
            "count": 10,
            "reported_on": "2026-12-14",
            "settles_on": "2026-12-15"
        }
    ],
    secondary_reports=[],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

assert confirmed_metrics["reported_units"] == 10
assert confirmed_metrics["confirmed_units"] == 10
assert confirmed_metrics["pending_units"] == 0

print("\nConfirmed outcome test passed.")


# ==========================================
# Test pending outcomes and secondary reports
# ==========================================

edge_case_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[
        {
            "delivery_id": "delivery_confirmed",
            "event": success_event,
            "stage": "outcome",
            "count": 5,
            "reported_on": "2026-12-14",
            "settles_on": None
        },
        {
            "delivery_id": "delivery_pending",
            "event": success_event,
            "stage": "outcome",
            "count": None,
            "reported_on": "2026-12-15",
            "settles_on": "2026-12-20"
        }
    ],
    secondary_reports=[
        {
            "delivery_id": "delivery_secondary_confirmed",
            "metric": secondary_metric,
            "numerator": 2,
            "denominator": 100,
            "reported_on": "2026-12-14",
            "settles_on": None
        },
        {
            "delivery_id": "delivery_secondary_pending",
            "metric": secondary_metric,
            "numerator": None,
            "denominator": 100,
            "reported_on": "2026-12-15",
            "settles_on": "2026-12-20"
        }
    ],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

assert edge_case_metrics["confirmed_units"] == 5
assert edge_case_metrics["pending_report_count"] == 1

assert edge_case_metrics["secondary_rate_pct"] == 2.0
assert edge_case_metrics["secondary_report_count"] == 1
assert edge_case_metrics["pending_secondary_report_count"] == 1

print("\nPending evidence test passed.")


# ==========================================
# Test replacement of older outcome snapshot
# ==========================================

replacement_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[
        {
            "delivery_id": "delivery_replacement",
            "event": success_event,
            "stage": "outcome",
            "count": 140,
            "reported_on": "2026-12-10",
            "settles_on": None
        },
        {
            "delivery_id": "delivery_replacement",
            "event": success_event,
            "stage": "outcome",
            "count": 70,
            "reported_on": "2026-12-12",
            "settles_on": None
        }
    ],
    secondary_reports=[],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

assert replacement_metrics["reported_units"] == 70
assert replacement_metrics["confirmed_units"] == 70

print("\nOutcome replacement snapshot test passed.")


# ==========================================
# Test replacement of older secondary snapshot
# ==========================================

secondary_replacement_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[],
    secondary_reports=[
        {
            "delivery_id": "delivery_secondary_replacement",
            "metric": secondary_metric,
            "numerator": 107,
            "denominator": 120,
            "reported_on": "2026-12-10",
            "settles_on": None
        },
        {
            "delivery_id": "delivery_secondary_replacement",
            "metric": secondary_metric,
            "numerator": 98,
            "denominator": 120,
            "reported_on": "2026-12-12",
            "settles_on": None
        }
    ],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

expected_secondary_rate = 98 / 120 * 100

assert abs(
    secondary_replacement_metrics["secondary_rate_pct"]
    - expected_secondary_rate
) < 0.000001

assert secondary_replacement_metrics["secondary_report_count"] == 1
assert secondary_replacement_metrics["pending_secondary_report_count"] == 0

print("\nSecondary replacement snapshot test passed.")


# ==========================================
# Test latest pending report replaces confirmed snapshot
# ==========================================

pending_replacement_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[
        {
            "delivery_id": "delivery_pending_replacement",
            "event": success_event,
            "stage": "outcome",
            "count": 70,
            "reported_on": "2026-12-10",
            "settles_on": None
        },
        {
            "delivery_id": "delivery_pending_replacement",
            "event": success_event,
            "stage": "outcome",
            "count": None,
            "reported_on": "2026-12-15",
            "settles_on": "2026-12-20"
        }
    ],
    secondary_reports=[],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

assert pending_replacement_metrics["reported_units"] == 0
assert pending_replacement_metrics["confirmed_units"] == 0
assert pending_replacement_metrics["pending_report_count"] == 1

print("\nPending replacement test passed.")


# ==========================================
# Test reports after as_of are ignored
# ==========================================

future_metrics = analyzer.calculate_metrics(
    deliveries=[
        {"spend_usd": 100}
    ],
    outcomes=[
        {
            "delivery_id": "delivery_future",
            "event": success_event,
            "stage": "outcome",
            "count": 50,
            "reported_on": "2026-12-17",
            "settles_on": None
        }
    ],
    secondary_reports=[],
    success_event=success_event,
    secondary_metric=secondary_metric,
    contribution_per_unit=22,
    as_of=as_of
)

assert future_metrics["reported_units"] == 0
assert future_metrics["confirmed_units"] == 0

print("\nFuture report exclusion test passed.")


# ==========================================
# Final result
# ==========================================

print("\nAll PerformanceAnalyzer integration tests passed.")
