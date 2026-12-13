
class CreativeTool:
    def __init__(self, repository):
        self.repository = repository

    def execute(self, arguments: dict) -> dict:
        case_id = arguments["case_id"]
        campaign_id = arguments["campaign_id"]
        as_of = arguments["as_of"]

        scopes = self.repository.get_eligible_scopes(case_id)
        scope_ids = [scope["scope_id"] for scope in scopes]

        ads = self.repository.get_campaign_ads(campaign_id)

        creative_evidence = []

        for ad in ads:
            deliveries = self.repository.get_ad_deliveries(
                ad["ad_id"], scope_ids, as_of
            )

            delivery_ids = [
                delivery["delivery_id"]
                for delivery in deliveries
            ]

            video_segments = self.repository.get_video_segment_metrics(
                delivery_ids, as_of
            )

            creative_evidence.append({
                "ad_id": ad["ad_id"],
                "ad_source": ad.get("ad_source"),
                "brand": ad.get("brand"),
                "ad_copy": ad.get("ad_copy"),
                "cta": ad.get("cta"),
                "media_path": ad.get("media_path"),
                "deliveries": deliveries,
                "video_segments": video_segments
            })

        return {
            "case_id": case_id,
            "creative_evidence": creative_evidence
        }
