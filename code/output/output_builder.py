
import json


class OutputBuilder:
    REQUIRED_COLUMNS = [
        "case_id",
        "allocations_json",
        "unallocated_budget_usd",
        "decision_metrics_json",
        "creative_recommendations_json",
        "comparisons_json",
        "evidence_refs_json",
        "rationale",
    ]

    def build_row(self, request: dict, result: dict, analysis=None) -> dict:
        analysis = analysis or {}
        recommendation = result["recommendation"]

        allocations = self._build_allocations(recommendation)

        decision_metrics = self._build_decision_metrics(
            request=request,
            result=result,
        )

        evidence_refs = self._build_evidence_refs(
            request=request,
            result=result,
        )

        creative_recommendations = self._normalize_analysis_items(
            analysis.get("creative_recommendations", [])
        )

        comparisons = self._normalize_analysis_items(
            analysis.get("comparisons", [])
        )

        rationale = analysis.get("rationale") or self._build_rationale(
            request=request,
            allocations=allocations,
            decision_metrics=decision_metrics,
            unallocated_budget=recommendation["unallocated_budget_usd"],
        )

        row = {
            "case_id": request["case_id"],
            "allocations_json": self._to_json(allocations),
            "unallocated_budget_usd": self._format_number(
                recommendation["unallocated_budget_usd"]
            ),
            "decision_metrics_json": self._to_json(decision_metrics),
            "creative_recommendations_json": self._to_json(
                creative_recommendations
            ),
            "comparisons_json": self._to_json(comparisons),
            "evidence_refs_json": self._to_json(evidence_refs),
            "rationale": rationale,
        }

        self.validate_row(row)
        return row

    def _build_allocations(self, recommendation: dict) -> list:
        allocations = []

        for allocation in recommendation.get("allocations", []):
            allocations.append({
                "ad_variant_id": allocation["ad_variant_id"],
                "scope": {
                    "scope_id": allocation["scope"]["scope_id"]
                },
                "allocation_usd": self._round(
                    allocation["allocation_usd"]
                ),
            })

        allocations.sort(
            key=lambda item: (
                item["scope"]["scope_id"],
                item["ad_variant_id"],
            ),
            reverse=True,
        )

        return allocations

    def _build_decision_metrics(
        self,
        request: dict,
        result: dict,
    ) -> list:
        recommendation = result["recommendation"]
        candidates = recommendation.get("evaluated_candidates", [])

        deliveries_by_ad_scope = result["deliveries_by_ad_scope"]

        objective = request["objective"]
        secondary_metric = request["secondary_metric"]
        secondary_operator = request["secondary_operator"]
        secondary_limit = float(request["secondary_limit_pct"])

        decision_metrics = []

        for candidate in candidates:
            ad_id = candidate["ad_id"]
            scope_id = candidate["scope_id"]

            deliveries = deliveries_by_ad_scope.get(
                ad_id, {}
            ).get(scope_id, [])

            if not deliveries:
                continue

            metrics = candidate["metrics"]

            primary_value, primary_status, primary_unit = (
                self._get_primary_value(objective, metrics)
            )

            secondary_status = self._get_secondary_status(metrics)
            secondary_value = None
            meets_limit = None

            if secondary_status == "confirmed":
                secondary_value = self._round(
                    metrics.get("secondary_rate_pct")
                )

                meets_limit = self._evaluate_limit(
                    secondary_value,
                    secondary_operator,
                    secondary_limit,
                )

            decision_metrics.append({
                "ad_variant_id": ad_id,
                "primary": {
                    "name": objective,
                    "value": primary_value,
                    "unit": primary_unit,
                    "status": primary_status,
                },
                "scope": {
                    "scope_id": scope_id
                },
                "secondary": {
                    "name": secondary_metric,
                    "value": secondary_value,
                    "unit": "percent",
                    "status": secondary_status,
                    "operator": secondary_operator,
                    "limit": self._round(secondary_limit),
                    "meets_limit": meets_limit,
                },
            })

        decision_metrics.sort(
            key=lambda item: (
                item["scope"]["scope_id"],
                item["ad_variant_id"],
            ),
            reverse=True,
        )

        return decision_metrics

    @staticmethod
    def _get_primary_value(objective: str, metrics: dict):
        if objective == "cost_per_outcome":
            value = metrics.get("cost_per_outcome")
            unit = "USD"

        elif objective == "max_confirmed_outcomes":
            value = metrics.get("confirmed_units")
            unit = "outcomes"

        elif objective == "net_value":
            value = metrics.get("historical_net_contribution")
            unit = "USD"

        else:
            raise ValueError(
                "Unsupported objective: {}".format(objective)
            )

        if value is not None:
            return OutputBuilder._round(value), "confirmed", unit

        if (
            metrics.get("pending_units", 0) > 0
            or metrics.get("pending_report_count", 0) > 0
        ):
            return None, "pending", unit

        return None, "unavailable", unit

    @staticmethod
    def _get_secondary_status(metrics: dict) -> str:
        if metrics.get("pending_secondary_report_count", 0) > 0:
            return "pending"

        if metrics.get("secondary_report_count", 0) > 0:
            return "confirmed"

        return "unavailable"

    @staticmethod
    def _evaluate_limit(value, operator: str, limit: float):
        if value is None:
            return None

        if operator == "<=":
            return value <= limit

        if operator == "<":
            return value < limit

        if operator == ">=":
            return value >= limit

        if operator == ">":
            return value > limit

        raise ValueError(
            "Unsupported secondary operator: {}".format(operator)
        )

    def _build_evidence_refs(
        self,
        request: dict,
        result: dict,
    ) -> list:
        evidence = []
        seen_ids = set()

        def add(source_id, detail):
            if not source_id or source_id in seen_ids:
                return

            seen_ids.add(source_id)

            evidence.append({
                "source_id": source_id,
                "detail": detail,
            })

        case_id = request["case_id"]

        add(
            case_id,
            "Request constraints and remaining campaign budget.",
        )

        scope_by_id = {
            scope["scope_id"]: scope
            for scope in result.get("eligible_scopes", [])
        }

        # Delivery evidence.
        for ad_id, scopes in result.get(
            "deliveries_by_ad_scope", {}
        ).items():
            for scope_id, deliveries in scopes.items():
                scope = scope_by_id.get(scope_id, {})
                location = scope.get("region") or scope_id

                for delivery in deliveries:
                    add(
                        delivery.get("delivery_id"),
                        "{} delivery in {} on {}".format(
                            ad_id,
                            location,
                            delivery.get("delivery_date"),
                        ),
                    )

        # Latest qualifying outcome reports available at the cutoff.
        success_event = request["success_event"]
        as_of = request["as_of"]

        for ad_id, reports in result.get(
            "outcomes_by_ad", {}
        ).items():
            matching = [
                report
                for report in reports
                if report.get("event") == success_event
                and report.get("stage") == "outcome"
                and report.get("reported_on", "") <= as_of
            ]

            latest = self._latest_reports(
                matching,
                ("delivery_id", "event", "stage"),
            )

            for report in latest:
                add(
                    report.get("report_id"),
                    "Qualifying outcome report for {}.".format(ad_id),
                )

        # Latest secondary reports, including pending reports.
        secondary_metric = request["secondary_metric"]

        for ad_id, reports in result.get(
            "secondary_reports_by_ad", {}
        ).items():
            matching = [
                report
                for report in reports
                if report.get("metric") == secondary_metric
                and report.get("reported_on", "") <= as_of
            ]

            latest = self._latest_reports(
                matching,
                ("delivery_id", "metric"),
            )

            for report in latest:
                detail = "Secondary metric report for {}.".format(ad_id)

                settles_on = report.get("settles_on")

                if settles_on and settles_on > as_of:
                    detail += " Pending settlement until {}.".format(
                        settles_on
                    )

                add(report.get("report_id"), detail)

        # Spending limits used to constrain recommendations.
        for ad_id, scopes in result.get("ad_limits_by_ad", {}).items():
            for scope_id, limits in scopes.items():
                for limit in limits:
                    add(
                        limit.get("limit_id"),
                        "Spending limit for {} in {}.".format(
                            ad_id,
                            scope_id,
                        ),
                    )

        # A/B comparison evidence.
        for comparison_id in result.get(
            "comparison_arms_by_id", {}
        ):
            add(
                comparison_id,
                "A/B test comparison evidence.",
            )

        # Video segment evidence.
        for ad_id, segments in result.get(
            "video_metrics_by_ad", {}
        ).items():
            for segment in segments:
                add(
                    segment.get("segment_report_id"),
                    "Video segment performance evidence for {}.".format(
                        ad_id
                    ),
                )

        return evidence

    @staticmethod
    def _latest_reports(reports: list, group_keys: tuple) -> list:
        latest = {}

        for report in reports:
            key = tuple(report[field] for field in group_keys)
            current = latest.get(key)

            if (
                current is None
                or report["reported_on"] > current["reported_on"]
            ):
                latest[key] = report

        return list(latest.values())

    def _build_rationale(
        self,
        request: dict,
        allocations: list,
        decision_metrics: list,
        unallocated_budget: float,
    ) -> str:
        if not allocations:
            return (
                "No allocation was recommended because the available "
                "evidence did not support an eligible investment."
            )

        funded = []

        for allocation in allocations:
            funded.append(
                "{} in {}: ${}".format(
                    allocation["ad_variant_id"],
                    allocation["scope"]["scope_id"],
                    self._format_number(
                        allocation["allocation_usd"]
                    ),
                )
            )

        rationale = (
            "Recommended allocations: " + "; ".join(funded) + "."
        )

        rationale += self._build_constraint_explanation(
            request,
            decision_metrics,
        )

        pending_count = sum(
            1
            for item in decision_metrics
            if item["secondary"]["status"] == "pending"
        )

        if pending_count:
            rationale += (
                " {} candidate(s) have pending secondary evidence; "
                "those results were not treated as confirmed."
            ).format(pending_count)

        if unallocated_budget > 0:
            rationale += (
                " ${} remains unallocated because eligible spending "
                "limits, capacity, or available evidence did not support "
                "allocating the full budget."
            ).format(self._format_number(unallocated_budget))

        return rationale

    @staticmethod
    def _build_constraint_explanation(
        request: dict,
        decision_metrics: list,
    ) -> str:
        failed = []

        for item in decision_metrics:
            secondary = item["secondary"]

            if (
                secondary["status"] == "confirmed"
                and secondary["meets_limit"] is False
            ):
                failed.append(
                    "{} in {}".format(
                        item["ad_variant_id"],
                        item["scope"]["scope_id"],
                    )
                )

        if not failed:
            return ""

        return (
            " The following candidates failed the secondary constraint "
            "and were not treated as eligible: {}. The constraint was "
            "{} {}%."
        ).format(
            ", ".join(failed),
            request["secondary_operator"],
            OutputBuilder._format_number(
                request["secondary_limit_pct"]
            ),
        )

    @staticmethod
    def _normalize_analysis_items(items) -> list:
        if not items:
            return []

        if isinstance(items, dict):
            return [items]

        if isinstance(items, list):
            return [
                item
                for item in items
                if isinstance(item, dict)
            ]

        return []

    @staticmethod
    def _round(value):
        if value is None:
            return None

        return round(float(value) + 0.0000000001, 2)

    @staticmethod
    def _format_number(value):
        rounded = OutputBuilder._round(value)

        if rounded is None:
            return ""

        if rounded == int(rounded):
            return str(int(rounded))

        return str(rounded)

    @staticmethod
    def _to_json(value):
        return json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    def validate_row(self, row: dict):
        if list(row.keys()) != self.REQUIRED_COLUMNS:
            raise ValueError(
                "Output row does not match required columns."
            )

        json_columns = [
            "allocations_json",
            "decision_metrics_json",
            "creative_recommendations_json",
            "comparisons_json",
            "evidence_refs_json",
        ]

        for column in json_columns:
            value = json.loads(row[column])

            if not isinstance(value, list):
                raise ValueError(
                    "{} must contain a JSON array.".format(column)
                )

        if not row["case_id"]:
            raise ValueError("case_id cannot be empty.")

        if not row["rationale"]:
            raise ValueError("rationale cannot be empty.")
