
import re
from math import floor
from typing import Optional


class RecommendationEngine:

    def recommend(self, request: dict, candidates: list) -> dict:

        if "fixed booking options" in (request.get("question") or ""):
            return self._recommend_fixed_options(request, candidates)

        budget = float(request["budget_usd"])
        objective = request["objective"]
        limit = float(request["secondary_limit_pct"])
        operator = request["secondary_operator"]
        incentive_cost = float(request.get("incentive_cost_usd") or 0)

        evaluated_candidates = []
        eligible_candidates = []

        for candidate in candidates:

            metrics = candidate["metrics"]
            secondary_rate = metrics["secondary_rate_pct"]
            cost_per_outcome = metrics["cost_per_outcome"]

            contribution_per_unit = self._get_contribution_per_unit(
                candidate
            )

            if secondary_rate is None:
                meets_limit = None
            elif operator == "<=":
                meets_limit = secondary_rate <= limit
            elif operator == "<":
                meets_limit = secondary_rate < limit
            elif operator == ">=":
                meets_limit = secondary_rate >= limit
            elif operator == ">":
                meets_limit = secondary_rate > limit
            else:
                raise ValueError("Unsupported secondary operator")

            meets_primary_evidence = (
                cost_per_outcome is not None
                and cost_per_outcome > 0
            )

            if objective == "net_value":
                meets_objective_evidence = (
                    contribution_per_unit is not None
                )
            else:
                meets_objective_evidence = True

            candidate["evaluation"] = {
                "secondary_rate_pct": secondary_rate,
                "meets_secondary_limit": meets_limit,
                "meets_primary_evidence": meets_primary_evidence,
                "meets_objective_evidence": meets_objective_evidence
            }

            evaluated_candidates.append(candidate)

            if (
                meets_limit is not True
                or not meets_primary_evidence
                or not meets_objective_evidence
            ):
                continue

            if (
                objective == "net_value"
                and (candidate.get("booking_terms") or {}).get(
                    "terms_type"
                ) == "financial_booking"
            ):
                if self._get_net_value_score(
                    candidate, incentive_cost
                ) <= 0:
                    continue

            eligible_candidates.append(candidate)

        if objective == "net_value":
            eligible_candidates.sort(
                key=lambda c: self._get_net_value_score(
                    c, incentive_cost
                ),
                reverse=True
            )

        elif objective == "cost_per_outcome":
            eligible_candidates.sort(
                key=lambda c: c["metrics"]["cost_per_outcome"]
            )

        elif objective == "max_confirmed_outcomes":
            eligible_candidates.sort(
                key=self._get_booking_projected_units,
                reverse=True
            )

        else:
            raise ValueError("Unsupported objective")

        allocations = []
        remaining_budget = budget
        remaining_scope_budgets = {}
        booking_selected = False

        for candidate in eligible_candidates:

            if remaining_budget <= 0:
                break

            booking_terms = candidate.get("booking_terms") or {}
            booking_price = booking_terms.get("booking_price_usd")
            is_booking = booking_price is not None

            if is_booking and booking_selected:
                continue

            scope_id = candidate["scope_id"]
            scope_limit = candidate["constraints"]["scope_max_spend_usd"]

            if scope_id not in remaining_scope_budgets:
                remaining_scope_budgets[scope_id] = scope_limit

            max_allocation = self._get_max_allocation(
                candidate,
                remaining_scope_budget=remaining_scope_budgets[scope_id]
            )

            if is_booking:
                booking_price = float(booking_price)

                if (
                    remaining_budget < booking_price
                    or max_allocation < booking_price
                ):
                    continue

                allocation = booking_price
            else:
                allocation = round(
                    min(remaining_budget, max_allocation), 2
                )

            if allocation <= 0:
                continue

            allocations.append({
                "ad_variant_id": candidate["ad_id"],
                "scope": {"scope_id": scope_id},
                "allocation_usd": allocation
            })

            candidate["allocated_projection"] = self._project_allocation(
                candidate, allocation, incentive_cost
            )

            remaining_budget = round(remaining_budget - allocation, 2)

            if remaining_scope_budgets[scope_id] is not None:
                remaining_scope_budgets[scope_id] = round(
                    remaining_scope_budgets[scope_id] - allocation, 2
                )

            if is_booking:
                booking_selected = True
                break

        return {
            "allocations": allocations,
            "unallocated_budget_usd": round(remaining_budget, 2),
            "evaluated_candidates": evaluated_candidates,
            "eligible_candidates": eligible_candidates
        }

    @staticmethod
    def _parse_fixed_options(question: str) -> list:
        """Read standalone and bundled booking options from the request."""
        options = []
        single = re.compile(
            r"([A-Z][\w -]+): spend \$(\d+) on (ad_\w+) in (\w+) for (\d+) "
            r"qualifying orders from (\d+) installs with (\d+) expected"
        )
        for name, amount, ad_id, region, orders, installs, removed in (
            single.findall(question)
        ):
            options.append({
                "name": name.strip(),
                "spend": [{"ad_id": ad_id, "region": region,
                           "amount": int(amount), "orders": int(orders)}],
                "orders": int(orders),
                "installs": {region: int(installs)},
                "uninstalls": {region: int(removed)},
            })

        bundle = re.search(r"([A-Z][\w -]+ bundle): (.*?)\. The bundle projects (.*?)\.",
                           question)
        if bundle:
            spend = [
                {"ad_id": ad_id, "region": region,
                 "amount": int(amount), "orders": int(orders)}
                for amount, region, ad_id, orders in re.findall(
                    r"\$(\d+) on (\w+) (ad_\w+) for (\d+)", bundle.group(2))
            ]
            counts = re.findall(r"(\d+) uninstall from (\d+) (\w+) installs",
                                bundle.group(3))
            options.append({
                "name": bundle.group(1).strip(),
                "spend": spend,
                "orders": sum(x["orders"] for x in spend),
                "installs": {r: int(n) for _, n, r in counts},
                "uninstalls": {r: int(u) for u, _, r in counts},
            })
        return options

    def _recommend_fixed_options(self, request: dict, candidates: list) -> dict:
        """Pick one of the mutually exclusive, non-proratable options."""
        question = request["question"]
        options = self._parse_fixed_options(question)
        if not options:
            raise ValueError("Could not parse the fixed booking options")

        budget = float(request["budget_usd"])
        combined_limit = float(request["secondary_limit_pct"])
        cap = re.search(r"(\d+(?:\.\d+)?)% uninstall cap in every", question)
        market_limit = float(cap.group(1)) if cap else combined_limit

        candidate_lookup = {
            (c["ad_id"], c.get("region")): c
            for c in candidates
        }

        evaluated_options = []

        for option in options:

            total_spend = sum(x["amount"] for x in option["spend"])
            total_installs = sum(option["installs"].values())
            total_uninstalls = sum(option["uninstalls"].values())

            combined_rate = (
                total_uninstalls / total_installs * 100
                if total_installs else 100
            )

            market_rates = {
                region: (
                    option["uninstalls"][region]
                    / installs * 100
                    if installs else 100
                )
                for region, installs in option["installs"].items()
            }

            caps_pass = True
            cap_checks = []

            for component in option["spend"]:

                candidate = candidate_lookup.get(
                    (component["ad_id"], component["region"])
                )

                if candidate is None:
                    caps_pass = False
                    cap_checks.append(False)
                    continue

                constraints = candidate["constraints"]

                scope_cap = constraints.get("scope_max_spend_usd")
                ad_cap = constraints.get("ad_max_spend_usd")

                component_passes = (
                    scope_cap is None
                    or component["amount"] <= float(scope_cap)
                )

                if ad_cap is not None:
                    component_passes = (
                        component_passes
                        and component["amount"] <= float(ad_cap)
                    )

                caps_pass = caps_pass and component_passes
                cap_checks.append(component_passes)

            markets_pass = all(
                rate <= market_limit
                for rate in market_rates.values()
            )

            combined_pass = combined_rate <= combined_limit
            budget_pass = total_spend <= budget

            feasible = (
                caps_pass
                and markets_pass
                and combined_pass
                and budget_pass
            )

            evaluated_options.append({
                **option,
                "total_spend": total_spend,
                "combined_uninstall_rate_pct": round(combined_rate, 4),
                "market_uninstall_rates_pct": market_rates,
                "feasible": feasible,
                "checks": {
                    "spending_caps": caps_pass,
                    "market_uninstall_limit": markets_pass,
                    "combined_uninstall_limit": combined_pass,
                    "budget": budget_pass
                }
            })

        feasible_options = [
            option
            for option in evaluated_options
            if option["feasible"]
        ]

        selected = max(
            feasible_options,
            key=lambda option: option["orders"],
            default=None
        )

        allocations = []

        if selected:

            for component in selected["spend"]:

                candidate = candidate_lookup[
                    (component["ad_id"], component["region"])
                ]

                allocations.append({
                    "ad_variant_id": component["ad_id"],
                    "scope": {
                        "scope_id": candidate["scope_id"]
                    },
                    "allocation_usd": float(component["amount"])
                })

                candidate["allocated_projection"] = {
                    "projected_units": component["orders"],
                    "projected_contribution": None,
                    "projected_net_contribution": None
                }

        allocated_budget = (
            selected["total_spend"] if selected else 0
        )

        return {
            "allocations": allocations,
            "unallocated_budget_usd": round(
                budget - allocated_budget, 2
            ),
            "evaluated_candidates": candidates,
            "eligible_candidates": [
                c for c in candidates
                if c.get("evaluation", {}).get(
                    "meets_primary_evidence"
                )
            ],
            "selected_option": (
                selected["name"] if selected else None
            ),
            "option_evaluations": evaluated_options
        }

    def _get_contribution_per_unit(self, candidate: dict) -> Optional[float]:

        booking_terms = candidate.get("booking_terms") or {}

        if booking_terms.get("terms_type") == "financial_booking":
            contribution = booking_terms.get("contribution_per_unit")
            if contribution is not None:
                return float(contribution)

        contribution = candidate["metrics"]["contribution_per_unit"]

        if contribution is None:
            return None

        return float(contribution)

    def _get_booking_projected_units(self, candidate: dict) -> float:

        booking_terms = candidate.get("booking_terms") or {}
        booking_price = booking_terms.get("booking_price_usd")
        cost_per_outcome = candidate["metrics"]["cost_per_outcome"]

        if booking_price is not None:
            if cost_per_outcome is None or cost_per_outcome <= 0:
                return 0

            return floor(float(booking_price) / cost_per_outcome + 1e-9)

        projected_units = candidate["projection"]["projected_units"]
        return projected_units if projected_units is not None else 0

    def _get_net_value_score(
        self, candidate: dict, incentive_cost: float
    ) -> float:

        cost_per_outcome = candidate["metrics"]["cost_per_outcome"]
        contribution_per_unit = self._get_contribution_per_unit(candidate)

        booking_terms = candidate.get("booking_terms") or {}
        booking_price = booking_terms.get("booking_price_usd")

        if (
            booking_terms.get("terms_type") == "financial_booking"
            and booking_price is not None
        ):
            booking_price = float(booking_price)
            projected_units = floor(
                booking_price / cost_per_outcome + 1e-9
            )

            return (
                projected_units
                * (contribution_per_unit - incentive_cost)
                - booking_price
            )

        return (contribution_per_unit / cost_per_outcome) - 1

    def _get_max_allocation(
        self,
        candidate: dict,
        remaining_scope_budget: Optional[float]
    ) -> float:

        constraints = candidate["constraints"]
        metrics = candidate["metrics"]
        limits = []

        scope_max = constraints["scope_max_spend_usd"]

        if scope_max is not None:
            limits.append(float(scope_max))

        if remaining_scope_budget is not None:
            limits.append(float(remaining_scope_budget))

        ad_max = constraints["ad_max_spend_usd"]

        if ad_max is not None:
            limits.append(float(ad_max))

        capacity = constraints["remaining_capacity"]

        if capacity is not None:
            cost_per_outcome = metrics["cost_per_outcome"]

            if cost_per_outcome is None or cost_per_outcome <= 0:
                return 0.0

            limits.append(float(capacity) * cost_per_outcome)

        if not limits:
            return float("inf")

        return max(0.0, min(limits))

    def _project_allocation(
        self,
        candidate: dict,
        allocation: float,
        incentive_cost: float = 0.0
    ) -> dict:

        cost_per_outcome = candidate["metrics"]["cost_per_outcome"]
        contribution_per_unit = self._get_contribution_per_unit(candidate)

        booking_terms = candidate.get("booking_terms") or {}
        booking_price = booking_terms.get("booking_price_usd")

        if cost_per_outcome is None or cost_per_outcome <= 0:
            return {
                "projected_units": None,
                "projected_contribution": None,
                "projected_net_contribution": None
            }

        projected_units = allocation / cost_per_outcome

        if (
            booking_terms.get("terms_type") in (
                "indivisible_booking",
                "financial_booking"
            )
            and booking_price is not None
        ):
            projected_units = floor(projected_units + 1e-9)

        if contribution_per_unit is None:
            return {
                "projected_units": round(projected_units, 3),
                "projected_contribution": None,
                "projected_net_contribution": None
            }

        projected_contribution = (
            projected_units * contribution_per_unit
        )

        if (
            booking_terms.get("terms_type") == "financial_booking"
            and booking_price is not None
        ):
            net_contribution = (
                projected_units
                * (contribution_per_unit - incentive_cost)
                - float(booking_price)
            )
        else:
            net_contribution = projected_contribution - allocation

        return {
            "projected_units": round(projected_units, 3),
            "projected_contribution": round(projected_contribution, 2),
            "projected_net_contribution": round(net_contribution, 2)
        }
