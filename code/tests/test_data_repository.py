
from code.data.data_repository import DataRepository
import csv
from pathlib import Path


repository = DataRepository("dataset")

as_of = "2026-12-16"


# 1. Test eligible scopes
scopes = repository.get_eligible_scopes("case_36")

print("Eligible scopes:")
for scope in scopes:
    print(scope)


# 2. Test campaign ads
ads = repository.get_campaign_ads("campaign_02")

print("\nCampaign ads:")
for ad in ads:
    print(ad)


# 3. Retrieve eligible scopes and their historical deliveries
scope_ids = [scope["scope_id"] for scope in scopes]

deliveries = repository.get_ad_deliveries(
    ad_id="ad_09",
    scope_ids=scope_ids,
    as_of=as_of
)

print("\nFiltered ad deliveries:")
for delivery in deliveries:
    print(delivery)


delivery_ids = [
    delivery["delivery_id"]
    for delivery in deliveries
]


# 4. Retrieve delivery outcomes
outcomes = repository.get_delivery_outcomes(
    delivery_ids=delivery_ids,
    as_of=as_of
)

print("\nDelivery outcomes:")
for outcome in outcomes:
    print(outcome)


# 5. Check spending limits for campaign ads
print("\nAd limits for campaign ads:")

for ad in ads:
    if ad["ad_source"] != "campaign":
        continue

    limits = repository.get_ad_limits(
        ad_id=ad["ad_id"],
        scope_id=scope_ids[0],
        as_of=as_of
    )

    print(ad["ad_id"], limits)


# 6. Retrieve secondary reports
secondary_reports = repository.get_delivery_secondary_reports(
    delivery_ids=delivery_ids,
    as_of=as_of
)

print("\nSecondary reports:")
for report in secondary_reports:
    print(report)


# 7. Retrieve completed A/B test records
ab_tests = repository.get_delivery_ab_tests(
    delivery_ids=delivery_ids,
    as_of=as_of
)

print("\nA/B tests for historical deliveries:")
for test in ab_tests:
    print(test)


# 8. Retrieve all arms of a specific A/B comparison
ab_test_arms = repository.get_ab_test_arms(
    comparison_id="ab-test_550",
    as_of=as_of
)

print("\nTarget A/B test arms:")
for arm in ab_test_arms:
    print(arm)


# 9. Retrieve delivery metrics for experiment arms
experiment_delivery_ids = ["delivery_529", "delivery_530"]

experiment_deliveries = repository.get_deliveries_by_ids(
    delivery_ids=experiment_delivery_ids,
    as_of=as_of
)

print("\nTarget experiment delivery metrics:")
for delivery in experiment_deliveries:
    print(delivery)


# 10. Retrieve experiment outcomes
experiment_outcomes = repository.get_delivery_outcomes(
    delivery_ids=experiment_delivery_ids,
    as_of=as_of
)

print("\nTarget experiment outcomes:")
for outcome in experiment_outcomes:
    print(outcome)


# 11. Retrieve experiment secondary reports
experiment_secondary = repository.get_delivery_secondary_reports(
    delivery_ids=experiment_delivery_ids,
    as_of=as_of
)

print("\nTarget experiment secondary reports:")
for report in experiment_secondary:
    print(report)


# 12. Retrieve video segment metrics
video_metrics = repository.get_video_segment_metrics(
    delivery_ids=experiment_delivery_ids,
    as_of=as_of
)

print("\nTarget experiment video segment metrics:")
for metric in video_metrics:
    print(metric)


# 13. Retrieve experiment scope
experiment_scope = repository.get_scope_by_id("scope_131")

print("\nTarget experiment scope:")
print(experiment_scope)


# 14. Retrieve case 36 marketing request
requests_path = Path("dataset/marketing_requests.csv")

with requests_path.open(
    "r", encoding="utf-8", newline=""
) as file:
    requests = csv.DictReader(file)

    case_request = next(
        row for row in requests
        if row["case_id"] == "case_36"
    )

print("\nCase 36 marketing request:")
print(case_request)


# 15. Retrieve historical deliveries for ad_11
ad_11_deliveries = repository.get_ad_deliveries(
    ad_id="ad_11",
    scope_ids=scope_ids,
    as_of=as_of
)

print("\nAd 11 historical deliveries:")
for delivery in ad_11_deliveries:
    print(delivery)


# 16. Retrieve outcomes for ad_11
ad_11_delivery_ids = [
    delivery["delivery_id"]
    for delivery in ad_11_deliveries
]

ad_11_outcomes = repository.get_delivery_outcomes(
    delivery_ids=ad_11_delivery_ids,
    as_of=as_of
)

print("\nAd 11 outcomes:")
for outcome in ad_11_outcomes:
    print(outcome)


# 17. Retrieve secondary reports for ad_11
ad_11_secondary = repository.get_delivery_secondary_reports(
    delivery_ids=ad_11_delivery_ids,
    as_of=as_of
)

print("\nAd 11 secondary reports:")
for report in ad_11_secondary:
    print(report)


# 18. Retrieve video segment metrics for ad_11
ad_11_video_metrics = repository.get_video_segment_metrics(
    delivery_ids=ad_11_delivery_ids,
    as_of=as_of
)

print("\nAd 11 video segment metrics:")
for metric in ad_11_video_metrics:
    print(metric)
