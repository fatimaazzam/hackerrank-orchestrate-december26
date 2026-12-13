
from pathlib import Path

from code.data.database import Database


class DataRepository:

    def __init__(self, dataset_path: str):
        dataset_dir = Path(dataset_path)

        self.databases = {
            "case_scopes": Database(dataset_dir / "case_scopes.sqlite"),
            "ads": Database(dataset_dir / "ads.sqlite"),
            "delivery_report": Database(dataset_dir / "delivery_report.sqlite"),
            "outcome_reports": Database(dataset_dir / "outcome_reports.sqlite"),
            "ad_limits": Database(dataset_dir / "ad_limits.sqlite"),
            "secondary_reports": Database(
                dataset_dir / "secondary_reports.sqlite"
            ),
            "ab_tests": Database(dataset_dir / "ab_tests.sqlite"),
            "video_segment_metrics": Database(
                dataset_dir / "video_segment_metrics.sqlite"
            ),
        }

    def get_eligible_scopes(self, case_id: str) -> list:
        query = """
            SELECT *
            FROM case_scopes
            WHERE case_id = ?
              AND eligible = 1
        """

        return self.databases["case_scopes"].fetch_all(
            query, (case_id,)
        )

    def get_campaign_ads(self, campaign_id: str) -> list:
        query = """
            SELECT *
            FROM ads
            WHERE campaign_id = ?
        """

        return self.databases["ads"].fetch_all(
            query, (campaign_id,)
        )

    def get_ad_deliveries(
        self, ad_id: str, scope_ids: list, as_of: str
    ) -> list:
        if not scope_ids:
            return []

        placeholders = ", ".join("?" for _ in scope_ids)

        query = f"""
            SELECT *
            FROM delivery_report
            WHERE ad_id = ?
              AND scope_id IN ({placeholders})
              AND delivery_date <= ?
        """

        params = (ad_id, *scope_ids, as_of)

        return self.databases["delivery_report"].fetch_all(
            query, params
        )

    def get_delivery_outcomes(
        self, delivery_ids: list, as_of: str
    ) -> list:
        if not delivery_ids:
            return []

        placeholders = ", ".join("?" for _ in delivery_ids)

        query = f"""
            SELECT *
            FROM outcome_reports
            WHERE delivery_id IN ({placeholders})
              AND reported_on <= ?
        """

        params = (*delivery_ids, as_of)

        return self.databases["outcome_reports"].fetch_all(
            query, params
        )

    def get_ad_limits(
        self, ad_id: str, scope_id: str, as_of: str
    ) -> list:
        query = """
            SELECT *
            FROM ad_limits
            WHERE ad_id = ?
              AND scope_id = ?
              AND effective_on <= ?
              AND reported_on <= ?
            ORDER BY effective_on DESC, reported_on DESC
        """

        params = (ad_id, scope_id, as_of, as_of)

        return self.databases["ad_limits"].fetch_all(
            query, params
        )

    def get_delivery_secondary_reports(
        self, delivery_ids: list, as_of: str
    ) -> list:
        if not delivery_ids:
            return []

        placeholders = ", ".join("?" for _ in delivery_ids)

        query = f"""
            SELECT *
            FROM secondary_reports
            WHERE delivery_id IN ({placeholders})
              AND reported_on <= ?
        """

        params = (*delivery_ids, as_of)

        return self.databases["secondary_reports"].fetch_all(
            query, params
        )

    def get_delivery_ab_tests(
        self, delivery_ids: list, as_of: str
    ) -> list:
        if not delivery_ids:
            return []

        placeholders = ", ".join("?" for _ in delivery_ids)

        query = f"""
            SELECT *
            FROM ab_tests
            WHERE delivery_id IN ({placeholders})
              AND reported_on <= ?
        """

        params = (*delivery_ids, as_of)

        return self.databases["ab_tests"].fetch_all(
            query, params
        )

    def get_ab_test_arms(
        self, comparison_id: str, as_of: str
    ) -> list:
        query = """
            SELECT *
            FROM ab_tests
            WHERE comparison_id = ?
              AND reported_on <= ?
            ORDER BY arm_id
        """

        return self.databases["ab_tests"].fetch_all(
            query, (comparison_id, as_of)
        )

    def get_deliveries_by_ids(
        self, delivery_ids: list, as_of: str
    ) -> list:
        if not delivery_ids:
            return []

        placeholders = ", ".join("?" for _ in delivery_ids)

        query = f"""
            SELECT *
            FROM delivery_report
            WHERE delivery_id IN ({placeholders})
              AND delivery_date <= ?
        """

        params = (*delivery_ids, as_of)

        return self.databases["delivery_report"].fetch_all(
            query, params
        )

    def get_video_segment_metrics(
        self, delivery_ids: list, as_of: str
    ) -> list:
        if not delivery_ids:
            return []

        placeholders = ", ".join("?" for _ in delivery_ids)

        query = f"""
            SELECT *
            FROM video_segment_metrics
            WHERE delivery_id IN ({placeholders})
              AND reported_on <= ?
            ORDER BY delivery_id, segment_start_ms
        """

        params = (*delivery_ids, as_of)

        return self.databases["video_segment_metrics"].fetch_all(
            query, params
        )

    def get_scope_by_id(self, scope_id: str):
        query = """
            SELECT *
            FROM case_scopes
            WHERE scope_id = ?
        """

        return self.databases["case_scopes"].fetch_one(
            query, (scope_id,)
        )
