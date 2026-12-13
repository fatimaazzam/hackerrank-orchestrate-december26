
from code.agent.recommendation_engine import RecommendationEngine

engine = RecommendationEngine()

request = {
    "case_id": "case_36",
    "objective": "net_value",
    "budget_usd": 125,
    "secondary_metric": "late_gift_fulfillment_rate",
    "secondary_operator": "<=",
    "secondary_limit_pct": 6
}

candidates = [
    {
        "ad_id": "ad_09",
        "scope_id": "scope_1379",
        "metrics": {
            "cost_per_outcome": 4.788,
            "confirmed_units": 280,
            "secondary_rate_pct": 3.614,
            "contribution_per_unit": 22
        },
        "projection": {
            "projected_units": 26.107,
            "projected_net_contribution": 449.35
        },
        "constraints": {
            "scope_max_spend_usd": 125,
            "ad_limit_found": False,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    },
    {
        "ad_id": "ad_11",
        "scope_id": "scope_1379",
        "metrics": {
            "cost_per_outcome": 5.985,
            "confirmed_units": 224,
            "secondary_rate_pct": 3.846,
            "contribution_per_unit": 25
        },
        "projection": {
            "projected_units": 20.886,
            "projected_net_contribution": 397.14
        },
        "constraints": {
            "scope_max_spend_usd": 125,
            "ad_limit_found": False,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    }
]


# 1. Basic recommendation.
result = engine.recommend(request, candidates)

assert result["allocations"][0]["ad_variant_id"] == "ad_09"
assert result["allocations"][0]["allocation_usd"] == 125
assert result["unallocated_budget_usd"] == 0

assert len(result["evaluated_candidates"]) == 2
assert len(result["eligible_candidates"]) == 2

for candidate in result["evaluated_candidates"]:
    assert candidate["evaluation"]["meets_secondary_limit"] is True
    assert candidate["evaluation"]["meets_primary_evidence"] is True
    assert candidate["evaluation"]["meets_objective_evidence"] is True

print("Basic recommendation test passed.")


# 2. Secondary constraint edge cases.
failed_candidate = {
    **candidates[0],
    "ad_id": "ad_12",
    "metrics": {
        **candidates[0]["metrics"],
        "secondary_rate_pct": 8.0
    }
}

pending_candidate = {
    **candidates[0],
    "ad_id": "ad_13",
    "metrics": {
        **candidates[0]["metrics"],
        "secondary_rate_pct": None
    }
}

edge_case_result = engine.recommend(
    request,
    candidates + [failed_candidate, pending_candidate]
)

assert len(edge_case_result["evaluated_candidates"]) == 4
assert len(edge_case_result["eligible_candidates"]) == 2

assert failed_candidate["evaluation"]["meets_secondary_limit"] is False
assert pending_candidate["evaluation"]["meets_secondary_limit"] is None

print("Secondary constraint edge-case tests passed.")


# 3. Maximum allocation with shared scope budget.
max_allocation = engine._get_max_allocation(
    candidates[0],
    remaining_scope_budget=80
)

assert max_allocation == 80

print("Shared scope budget limit test passed.")


# 4. Ad-specific spending limit.
candidate_with_ad_limit = {
    **candidates[0],
    "constraints": {
        **candidates[0]["constraints"],
        "ad_max_spend_usd": 50
    }
}

max_allocation = engine._get_max_allocation(
    candidate_with_ad_limit,
    remaining_scope_budget=80
)

assert max_allocation == 50

print("Ad-specific spending limit test passed.")


# 5. Remaining capacity does not limit allocation
# when its converted spending limit exceeds the budget.
candidate_with_capacity = {
    **candidates[0],
    "constraints": {
        **candidates[0]["constraints"],
        "remaining_capacity": 30
    }
}

max_allocation = engine._get_max_allocation(
    candidate_with_capacity,
    remaining_scope_budget=80
)

assert max_allocation == 80


# 6. Remaining capacity limits allocation when capacity is lower.
candidate_with_capacity["constraints"]["remaining_capacity"] = 10

max_allocation = engine._get_max_allocation(
    candidate_with_capacity,
    remaining_scope_budget=80
)

assert abs(max_allocation - 47.88) < 0.001

print("Remaining capacity constraint tests passed.")


# 7. Zero remaining capacity prevents allocation.
candidate_with_capacity["constraints"]["remaining_capacity"] = 0

max_allocation = engine._get_max_allocation(
    candidate_with_capacity,
    remaining_scope_budget=80
)

assert max_allocation == 0

print("Zero remaining capacity test passed.")


# 8. Shared scope budget across candidates.
shared_scope_candidates = [
    {
        **candidates[0],
        "ad_id": "ad_20",
        "projection": {
            "projected_units": 30,
            "projected_net_contribution": 500
        }
    },
    {
        **candidates[1],
        "ad_id": "ad_21",
        "projection": {
            "projected_units": 25,
            "projected_net_contribution": 400
        }
    }
]

shared_scope_result = engine.recommend(
    request,
    shared_scope_candidates
)

total_scope_allocation = sum(
    allocation["allocation_usd"]
    for allocation in shared_scope_result["allocations"]
    if allocation["scope"]["scope_id"] == "scope_1379"
)

assert total_scope_allocation <= 125

print("Shared scope allocation test passed.")


# 9. Allocation across multiple scopes.
multi_scope_candidates = [
    {
        **candidates[0],
        "ad_id": "ad_20",
        "scope_id": "scope_A",
        "constraints": {
            **candidates[0]["constraints"],
            "scope_max_spend_usd": 80
        },
        "projection": {
            "projected_units": 30,
            "projected_net_contribution": 500
        }
    },
    {
        **candidates[1],
        "ad_id": "ad_21",
        "scope_id": "scope_B",
        "constraints": {
            **candidates[1]["constraints"],
            "scope_max_spend_usd": 100
        },
        "projection": {
            "projected_units": 25,
            "projected_net_contribution": 400
        }
    }
]

multi_scope_result = engine.recommend(
    request,
    multi_scope_candidates
)

assert len(multi_scope_result["allocations"]) == 2

assert sum(
    allocation["allocation_usd"]
    for allocation in multi_scope_result["allocations"]
) == 125

print("Multi-scope allocation test passed.")


# 10. Max confirmed outcomes objective.
engine = RecommendationEngine()

request = {
    "budget_usd": 100,
    "objective": "max_confirmed_outcomes",
    "secondary_limit_pct": 6,
    "secondary_operator": "<="
}

candidates = [
    {
        "ad_id": "ad_A",
        "scope_id": "scope_A",
        "metrics": {
            "cost_per_outcome": 5,
            "confirmed_units": 100,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 20,
            "projected_net_contribution": 300
        },
        "constraints": {
            "scope_max_spend_usd": 100,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    },
    {
        "ad_id": "ad_B",
        "scope_id": "scope_B",
        "metrics": {
            "cost_per_outcome": 10,
            "confirmed_units": 500,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 10,
            "projected_net_contribution": 100
        },
        "constraints": {
            "scope_max_spend_usd": 100,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    }
]

result = engine.recommend(request, candidates)

assert result["allocations"][0]["ad_variant_id"] == "ad_A"

print("Max confirmed outcomes objective test passed.")


# 11. Cost per outcome objective.
engine = RecommendationEngine()

request = {
    "budget_usd": 100,
    "objective": "cost_per_outcome",
    "secondary_limit_pct": 6,
    "secondary_operator": "<="
}

candidates = [
    {
        "ad_id": "ad_A",
        "scope_id": "scope_A",
        "metrics": {
            "cost_per_outcome": 8,
            "confirmed_units": 100,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 12.5,
            "projected_net_contribution": 150
        },
        "constraints": {
            "scope_max_spend_usd": 100,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    },
    {
        "ad_id": "ad_B",
        "scope_id": "scope_B",
        "metrics": {
            "cost_per_outcome": 4,
            "confirmed_units": 200,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 25,
            "projected_net_contribution": 400
        },
        "constraints": {
            "scope_max_spend_usd": 100,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    },
    {
        "ad_id": "ad_C",
        "scope_id": "scope_C",
        "metrics": {
            "cost_per_outcome": None,
            "confirmed_units": 0,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": None,
            "projected_net_contribution": None
        },
        "constraints": {
            "scope_max_spend_usd": 100,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    }
]

result = engine.recommend(request, candidates)

assert len(result["eligible_candidates"]) == 2
assert result["eligible_candidates"][0]["ad_id"] == "ad_B"
assert result["eligible_candidates"][1]["ad_id"] == "ad_A"

candidate_c = next(
    candidate
    for candidate in result["evaluated_candidates"]
    if candidate["ad_id"] == "ad_C"
)

assert candidate_c["evaluation"]["meets_primary_evidence"] is False
assert candidate_c["evaluation"]["meets_objective_evidence"] is True

assert all(
    candidate["ad_id"] != "ad_C"
    for candidate in result["eligible_candidates"]
)

assert result["allocations"][0]["ad_variant_id"] == "ad_B"

print("Cost per outcome objective test passed.")


# 12. Net value objective with missing contribution evidence.
engine = RecommendationEngine()

request = {
    "budget_usd": 100,
    "objective": "net_value",
    "secondary_limit_pct": 6,
    "secondary_operator": "<="
}

candidate_with_missing_contribution = {
    "ad_id": "ad_D",
    "scope_id": "scope_D",
    "metrics": {
        "cost_per_outcome": 5,
        "confirmed_units": 100,
        "secondary_rate_pct": 3,
        "contribution_per_unit": None
    },
    "projection": {
        "projected_units": 20,
        "projected_net_contribution": None
    },
    "constraints": {
        "scope_max_spend_usd": 100,
        "ad_max_spend_usd": None,
        "remaining_capacity": None
    }
}

result = engine.recommend(
    request,
    [candidate_with_missing_contribution]
)

assert len(result["evaluated_candidates"]) == 1
assert len(result["eligible_candidates"]) == 0
assert len(result["allocations"]) == 0

assert (
    result["evaluated_candidates"][0]["evaluation"]
    ["meets_objective_evidence"] is False
)

assert result["unallocated_budget_usd"] == 100

print("Missing objective evidence test passed.")


# 13. Shared scope allocation with individual ad limits.
engine = RecommendationEngine()

request = {
    "budget_usd": 125,
    "objective": "net_value",
    "secondary_limit_pct": 6,
    "secondary_operator": "<="
}

candidates = [
    {
        "ad_id": "ad_A",
        "scope_id": "scope_A",
        "metrics": {
            "cost_per_outcome": 5,
            "confirmed_units": 100,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 25,
            "projected_net_contribution": 375
        },
        "constraints": {
            "scope_max_spend_usd": 125,
            "ad_max_spend_usd": 40,
            "remaining_capacity": None
        }
    },
    {
        "ad_id": "ad_B",
        "scope_id": "scope_A",
        "metrics": {
            "cost_per_outcome": 10,
            "confirmed_units": 200,
            "secondary_rate_pct": 3,
            "contribution_per_unit": 20
        },
        "projection": {
            "projected_units": 12.5,
            "projected_net_contribution": 125
        },
        "constraints": {
            "scope_max_spend_usd": 125,
            "ad_max_spend_usd": None,
            "remaining_capacity": None
        }
    }
]

result = engine.recommend(request, candidates)

assert len(result["allocations"]) == 2

assert result["allocations"][0]["ad_variant_id"] == "ad_A"
assert result["allocations"][0]["allocation_usd"] == 40

assert result["allocations"][1]["ad_variant_id"] == "ad_B"
assert result["allocations"][1]["allocation_usd"] == 85

assert result["unallocated_budget_usd"] == 0

assert candidates[0]["allocated_projection"]["projected_units"] == 8
assert candidates[1]["allocated_projection"]["projected_units"] == 8.5

print("Shared scope allocation with individual ad limits test passed.")

print("\nAll RecommendationEngine tests passed.")
