
class CampaignTool:
    def __init__(self, repository, dataset_path):
        from pathlib import Path

        self.repository = repository
        self.brief_directory = Path(dataset_path) / "campaign_briefs"

    def execute(self, arguments: dict) -> dict:
        case_id = arguments["case_id"]
        campaign_id = arguments["campaign_id"]

        scopes = self.repository.get_eligible_scopes(case_id)
        ads = self.repository.get_campaign_ads(campaign_id)

        brief = None

        for path in self.brief_directory.glob("*.md"):
            content = path.read_text(encoding="utf-8")
            if campaign_id in content:
                brief = content
                break

        return {
            "case_id": case_id,
            "campaign_id": campaign_id,
            "campaign_brief": brief,
            "eligible_scopes": scopes,
            "campaign_ads": ads
        }
