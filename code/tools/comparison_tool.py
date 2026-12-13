
class ComparisonTool:
    def __init__(self, repository):
        self.repository = repository

    def execute(self, arguments: dict) -> dict:
        case_id = arguments["case_id"]
        campaign_id = arguments["campaign_id"]
        as_of = arguments["as_of"]

        scopes = self.repository.get_eligible_scopes(case_id)
        scope_ids = [scope["scope_id"] for scope in scopes]

        ads = self.repository.get_campaign_ads(campaign_id)

        comparisons = {}
        
        for ad in ads:
            deliveries = self.repository.get_ad_deliveries(
                ad["ad_id"], scope_ids, as_of
            )

            delivery_ids = [
                delivery["delivery_id"]
                for delivery in deliveries
            ]

            reports = self.repository.get_delivery_ab_tests(
                delivery_ids, as_of
            )

            for report in reports:
                comparison_id = report["comparison_id"]

                if comparison_id in comparisons:
                    continue

                arms = self.repository.get_ab_test_arms(
                    comparison_id, as_of
                )

                comparisons[comparison_id] = {
                    "comparison_id": comparison_id,
                    "arms": arms
                }

        return {
            "case_id": case_id,
            "comparisons": list(comparisons.values())
        }
