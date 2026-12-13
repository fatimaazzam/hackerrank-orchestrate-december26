
from typing import Optional


class PerformanceAnalyzer:

    @staticmethod
    def _get_latest_reports(
        reports: list,
        group_keys: tuple,
        as_of: str
    ) -> list:
        """
        Return the latest report for each group, considering only
        reports published on or before as_of.

        A newer pending report replaces an older confirmed report.
        """

        latest_reports = {}

        for report in reports:
            if report["reported_on"] > as_of:
                continue

            group_key = tuple(
                report[key]
                for key in group_keys
            )

            current = latest_reports.get(group_key)

            if (
                current is None
                or report["reported_on"] > current["reported_on"]
            ):
                latest_reports[group_key] = report

        return list(latest_reports.values())

    def calculate_metrics(
        self,
        deliveries: list,
        outcomes: list,
        secondary_reports: list,
        success_event: str,
        secondary_metric: str,
        contribution_per_unit: Optional[float],
        as_of: str
    ) -> dict:

        # 1. Calculate total historical spend
        total_spend = sum(
            delivery["spend_usd"]
            for delivery in deliveries
        )

        # 2. Filter outcomes matching the requested success event
        matching_outcomes = [
            outcome
            for outcome in outcomes
            if outcome["event"] == success_event
            and outcome["stage"] == "outcome"
        ]

        # 3. Keep only the latest report per delivery and event
        latest_outcomes = self._get_latest_reports(
            reports=matching_outcomes,
            group_keys=("delivery_id", "event", "stage"),
            as_of=as_of
        )

        # 4. Calculate reported, confirmed, and pending units
        reported_units = sum(
            outcome["count"]
            for outcome in latest_outcomes
            if outcome["count"] is not None
        )

        confirmed_units = sum(
            outcome["count"]
            for outcome in latest_outcomes
            if outcome["count"] is not None
            and (
                outcome["settles_on"] is None
                or outcome["settles_on"] <= as_of
            )
        )

        pending_units = sum(
            outcome["count"]
            for outcome in latest_outcomes
            if outcome["count"] is not None
            and outcome["settles_on"] is not None
            and outcome["settles_on"] > as_of
        )

        pending_report_count = sum(
            1
            for outcome in latest_outcomes
            if outcome["count"] is None
        )

        # 5. Filter secondary reports for the requested metric
        matching_secondary = [
            report
            for report in secondary_reports
            if report["metric"] == secondary_metric
        ]

        # 6. Keep only the latest report per delivery and metric
        latest_secondary = self._get_latest_reports(
            reports=matching_secondary,
            group_keys=("delivery_id", "metric"),
            as_of=as_of
        )

        available_secondary = [
            report
            for report in latest_secondary
            if report["numerator"] is not None
            and report["denominator"] is not None
            and (
                report["settles_on"] is None
                or report["settles_on"] <= as_of
            )
        ]

        pending_secondary_report_count = (
            len(latest_secondary) - len(available_secondary)
        )

        numerator = sum(
            report["numerator"]
            for report in available_secondary
        )

        denominator = sum(
            report["denominator"]
            for report in available_secondary
        )

        secondary_rate = (
            numerator / denominator * 100
            if denominator > 0
            else None
        )

        # 7. Calculate historical cost per confirmed outcome
        cost_per_outcome = (
            total_spend / confirmed_units
            if confirmed_units > 0
            else None
        )

        # 8. Calculate historical contribution when available
        historical_contribution = (
            confirmed_units * contribution_per_unit
            if contribution_per_unit is not None
            else None
        )

        historical_net_contribution = (
            historical_contribution - total_spend
            if historical_contribution is not None
            else None
        )

        return {
            "total_spend": total_spend,
            "reported_units": reported_units,
            "confirmed_units": confirmed_units,
            "pending_units": pending_units,
            "pending_report_count": pending_report_count,
            "cost_per_outcome": cost_per_outcome,
            "contribution_per_unit": contribution_per_unit,
            "historical_contribution": historical_contribution,
            "historical_net_contribution": historical_net_contribution,
            "secondary_metric": secondary_metric,
            "secondary_rate_pct": secondary_rate,
            "secondary_report_count": len(available_secondary),
            "pending_secondary_report_count": pending_secondary_report_count,
        }

    def project_metrics(
        self,
        historical_metrics: dict,
        budget: float
    ) -> dict:

        cost_per_outcome = historical_metrics["cost_per_outcome"]
        contribution_per_unit = historical_metrics["contribution_per_unit"]

        if cost_per_outcome is None or cost_per_outcome <= 0:
            return {
                "projected_units": None,
                "projected_contribution": None,
                "projected_net_contribution": None
            }

        # 1. Project units using historical cost per confirmed outcome
        projected_units = budget / cost_per_outcome

        # 2. Calculate projected contribution when available
        projected_contribution = (
            projected_units * contribution_per_unit
            if contribution_per_unit is not None
            else None
        )

        projected_net_contribution = (
            projected_contribution - budget
            if projected_contribution is not None
            else None
        )

        return {
            "projected_units": projected_units,
            "projected_contribution": projected_contribution,
            "projected_net_contribution": projected_net_contribution
        }
