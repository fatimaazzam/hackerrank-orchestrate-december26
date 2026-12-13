
class PerformanceTool:
    def __init__(self, repository, performance_analyzer):
        self.repository = repository
        self.performance_analyzer = performance_analyzer

    def execute(self, arguments: dict) -> dict:
        case_id = arguments["case_id"]
        campaign_id = arguments["campaign_id"]
        as_of = arguments["as_of"]
        success_event = arguments["success_event"]
        secondary_metric = arguments["secondary_metric"]

        scopes = self.repository.get_eligible_scopes(case_id)
        ads = self.repository.get_campaign_ads(campaign_id)

        results = []

        for ad in ads:
            ad_id = ad["ad_id"]

            deliveries = self.repository.get_ad_deliveries(
                ad_id,
                [scope["scope_id"] for scope in scopes],
                as_of
            )

            for scope in scopes:
                scope_id = scope["scope_id"]

                scope_deliveries = [
                    delivery for delivery in deliveries
                    if delivery["scope_id"] == scope_id
                ]

                delivery_ids = [
                    delivery["delivery_id"]
                    for delivery in scope_deliveries
                ]

                outcomes = self.repository.get_delivery_outcomes(
                    delivery_ids, as_of
                )

                secondary_reports = (
                    self.repository.get_delivery_secondary_reports(
                        delivery_ids, as_of
                    )
                )

                metrics = self.performance_analyzer.calculate_metrics(
                    deliveries=scope_deliveries,
                    outcomes=outcomes,
                    secondary_reports=secondary_reports,
                    success_event=success_event,
                    secondary_metric=secondary_metric,
                    contribution_per_unit=None,
                    as_of=as_of
                )

                limits = []

                if ad.get("ad_source") != "peer":
                    limits = self.repository.get_ad_limits(
                        ad_id, scope_id, as_of
                    )

                results.append({
                    "ad_id": ad_id,
                    "ad_source": ad.get("ad_source"),
                    "scope_id": scope_id,
                    "deliveries": scope_deliveries,
                    "outcomes": outcomes,
                    "secondary_reports": secondary_reports,
                    "metrics": metrics,
                    "ad_limits": limits
                })

        return {
            "case_id": case_id,
            "as_of": as_of,
            "results": results
        }
