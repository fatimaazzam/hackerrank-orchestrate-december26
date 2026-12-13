
from code.data.data_repository import DataRepository
from code.analysis.performance_analyzer import PerformanceAnalyzer
from code.analysis.booking_terms_parser import BookingTermsParser
from code.agent.recommendation_engine import RecommendationEngine


class AgentOrchestrator:

    def __init__(self, dataset_path: str):
        self.repository = DataRepository(dataset_path)
        self.performance_analyzer = PerformanceAnalyzer()
        self.booking_terms_parser = BookingTermsParser()
        self.recommendation_engine = RecommendationEngine()

    def process_request(self, request: dict) -> dict:

        case_id = request["case_id"]
        campaign_id = request["campaign_id"]
        as_of = request["as_of"]

        success_event = request["success_event"]
        secondary_metric = request["secondary_metric"]
        budget = request["budget_usd"]

        contribution_per_unit_by_ad = request.get(
            "contribution_per_unit_by_ad", {}
        )

        # Net-value requests may state one value per outcome in a column.
        default_contribution = None
        if request["objective"] == "net_value" and request.get("outcome_value_usd"):
            default_contribution = float(request["outcome_value_usd"])

        eligible_scopes = self.repository.get_eligible_scopes(case_id)

        scope_ids = [
            scope["scope_id"]
            for scope in eligible_scopes
        ]

        campaign_ads = self.repository.get_campaign_ads(campaign_id)

        deliveries_by_ad = {}
        outcomes_by_ad = {}
        secondary_reports_by_ad = {}
        ad_limits_by_ad = {}
        metrics_by_ad = {}

        deliveries_by_ad_scope = {}
        outcomes_by_ad_scope = {}
        secondary_reports_by_ad_scope = {}
        metrics_by_ad_scope = {}

        comparisons_by_ad = {}
        comparison_arms_by_id = {}
        video_metrics_by_ad = {}

        candidates = []

        for ad in campaign_ads:

            ad_id = ad["ad_id"]
            is_peer = ad.get("ad_source") == "peer"

            deliveries = self.repository.get_ad_deliveries(
                ad_id=ad_id,
                scope_ids=scope_ids,
                as_of=as_of
            )

            deliveries_by_ad[ad_id] = deliveries

            outcomes_by_ad[ad_id] = []
            secondary_reports_by_ad[ad_id] = []
            comparisons_by_ad[ad_id] = []
            video_metrics_by_ad[ad_id] = []

            deliveries_by_ad_scope[ad_id] = {}
            outcomes_by_ad_scope[ad_id] = {}
            secondary_reports_by_ad_scope[ad_id] = {}
            metrics_by_ad_scope[ad_id] = {}
            ad_limits_by_ad[ad_id] = {}

            for scope in eligible_scopes:

                scope_id = scope["scope_id"]

                scope_deliveries = [
                    delivery
                    for delivery in deliveries
                    if delivery["scope_id"] == scope_id
                ]

                deliveries_by_ad_scope[ad_id][scope_id] = (
                    scope_deliveries
                )

                delivery_ids = [
                    delivery["delivery_id"]
                    for delivery in scope_deliveries
                ]

                if delivery_ids:

                    scope_outcomes = (
                        self.repository.get_delivery_outcomes(
                            delivery_ids=delivery_ids,
                            as_of=as_of
                        )
                    )

                    scope_secondary_reports = (
                        self.repository.get_delivery_secondary_reports(
                            delivery_ids=delivery_ids,
                            as_of=as_of
                        )
                    )

                    scope_comparisons = (
                        self.repository.get_delivery_ab_tests(
                            delivery_ids=delivery_ids,
                            as_of=as_of
                        )
                    )

                    scope_video_metrics = (
                        self.repository.get_video_segment_metrics(
                            delivery_ids=delivery_ids,
                            as_of=as_of
                        )
                    )

                else:
                    scope_outcomes = []
                    scope_secondary_reports = []
                    scope_comparisons = []
                    scope_video_metrics = []

                outcomes_by_ad_scope[ad_id][scope_id] = (
                    scope_outcomes
                )

                secondary_reports_by_ad_scope[ad_id][scope_id] = (
                    scope_secondary_reports
                )

                outcomes_by_ad[ad_id].extend(scope_outcomes)

                secondary_reports_by_ad[ad_id].extend(
                    scope_secondary_reports
                )

                comparisons_by_ad[ad_id].extend(scope_comparisons)

                video_metrics_by_ad[ad_id].extend(
                    scope_video_metrics
                )

                for comparison in scope_comparisons:

                    comparison_id = comparison.get("comparison_id")

                    if (
                        comparison_id
                        and comparison_id not in comparison_arms_by_id
                    ):
                        comparison_arms_by_id[comparison_id] = (
                            self.repository.get_ab_test_arms(
                                comparison_id=comparison_id,
                                as_of=as_of
                            )
                        )

                scope_metrics = (
                    self.performance_analyzer.calculate_metrics(
                        deliveries=scope_deliveries,
                        outcomes=scope_outcomes,
                        secondary_reports=scope_secondary_reports,
                        success_event=success_event,
                        secondary_metric=secondary_metric,
                        contribution_per_unit=(
                            contribution_per_unit_by_ad.get(
                                ad_id, default_contribution
                            )
                        ),
                        as_of=as_of
                    )
                )

                metrics_by_ad_scope[ad_id][scope_id] = scope_metrics

                if is_peer:
                    continue

                limits = self.repository.get_ad_limits(
                    ad_id=ad_id,
                    scope_id=scope_id,
                    as_of=as_of
                )

                ad_limits_by_ad[ad_id][scope_id] = limits

                limit = limits[0] if limits else {}

                booking_terms = None

                for limit_record in limits:

                    parsed_terms = self.booking_terms_parser.parse(
                        limit_record.get("reason", "")
                    )

                    if parsed_terms["terms_type"] in (
                        "indivisible_booking",
                        "financial_booking"
                    ):
                        booking_terms = {
                            **parsed_terms,
                            "limit_id": limit_record["limit_id"],
                            "effective_on": limit_record["effective_on"],
                            "reported_on": limit_record["reported_on"]
                        }
                        break

                if (
                    scope_metrics["cost_per_outcome"] is not None
                    and scope_metrics["cost_per_outcome"] > 0
                ):
                    projection = (
                        self.performance_analyzer.project_metrics(
                            historical_metrics=scope_metrics,
                            budget=min(
                                budget,
                                scope["max_spend_usd"]
                                if scope.get("max_spend_usd") is not None
                                else budget
                            )
                        )
                    )
                else:
                    projection = {
                        "projected_units": None,
                        "projected_contribution": None,
                        "projected_net_contribution": None
                    }

                candidates.append({
                    "ad_id": ad_id,
                    "scope_id": scope_id,
                    "region": scope["region"],
                    "metrics": scope_metrics,
                    "projection": projection,
                    "booking_terms": booking_terms,
                    "constraints": {
                        "scope_max_spend_usd": (
                            scope["max_spend_usd"]
                        ),
                        "ad_limit_found": bool(limits),
                        "ad_max_spend_usd": (
                            limit.get("max_spend_usd")
                        ),
                        "remaining_capacity": (
                            limit.get("remaining_capacity")
                        )
                    }
                })

            metrics_by_ad[ad_id] = (
                self.performance_analyzer.calculate_metrics(
                    deliveries=deliveries,
                    outcomes=outcomes_by_ad[ad_id],
                    secondary_reports=secondary_reports_by_ad[ad_id],
                    success_event=success_event,
                    secondary_metric=secondary_metric,
                    contribution_per_unit=(
                        contribution_per_unit_by_ad.get(
                                ad_id, default_contribution
                            )
                    ),
                    as_of=as_of
                )
            )

        recommendation_request = {
            "case_id": case_id,
            "campaign_id": campaign_id,
            "as_of": as_of,
            "budget_usd": budget,
            "objective": request["objective"],
            "secondary_metric": secondary_metric,
            "secondary_operator": request["secondary_operator"],
            "secondary_limit_pct": request["secondary_limit_pct"],
            "question": request.get("question"),
            "outcome_value_usd": request.get("outcome_value_usd"),
            "incentive_cost_usd": request.get("incentive_cost_usd")
        }

        recommendation = self.recommendation_engine.recommend(
            recommendation_request,
            candidates
        )

        return {
            "case_id": case_id,
            "campaign_id": campaign_id,
            "as_of": as_of,
            "eligible_scopes": eligible_scopes,
            "campaign_ads": campaign_ads,
            "deliveries_by_ad": deliveries_by_ad,
            "outcomes_by_ad": outcomes_by_ad,
            "secondary_reports_by_ad": secondary_reports_by_ad,
            "ad_limits_by_ad": ad_limits_by_ad,
            "metrics_by_ad": metrics_by_ad,
            "deliveries_by_ad_scope": deliveries_by_ad_scope,
            "outcomes_by_ad_scope": outcomes_by_ad_scope,
            "secondary_reports_by_ad_scope": (
                secondary_reports_by_ad_scope
            ),
            "metrics_by_ad_scope": metrics_by_ad_scope,
            "comparisons_by_ad": comparisons_by_ad,
            "comparison_arms_by_id": comparison_arms_by_id,
            "video_metrics_by_ad": video_metrics_by_ad,
            "candidates": candidates,
            "recommendation": recommendation
        }
