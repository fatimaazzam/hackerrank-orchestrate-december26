
from code.analysis.booking_terms_parser import BookingTermsParser


def test_indivisible_booking():
    reason = (
        "Signed indivisible booking for the next flight: "
        "$150 total, one market and ad. "
        "This is the full block price, not a per-arm test fee. "
        "Capacity is already included in the quote. No partial placement."
    )

    result = BookingTermsParser.parse(reason)

    assert result["terms_type"] == "indivisible_booking"
    assert result["booking_price_usd"] == 150.0
    assert result["is_indivisible"] is True


def test_financial_booking():
    reason = (
        "Signed account finance terms for this full $125 booking. "
        "Contribution is $17.80 per qualifying order, "
        "after merchandise and fulfillment costs and before "
        "the per-order incentive. Use these terms for this reservation only."
    )

    result = BookingTermsParser.parse(reason)

    assert result["terms_type"] == "financial_booking"
    assert result["booking_price_usd"] == 125.0
    assert result["contribution_per_unit"] == 17.80


def test_provisional_booking():
    reason = (
        "Earlier provisional booking quote. "
        "The signed quote supersedes it."
    )

    result = BookingTermsParser.parse(reason)

    assert result["terms_type"] == "provisional"
    assert result["booking_price_usd"] is None


def test_unrelated_reason():
    reason = (
        "Current approved ceiling for this delivery line."
    )

    result = BookingTermsParser.parse(reason)

    assert result["terms_type"] == "other"
    assert result["booking_price_usd"] is None


if __name__ == "__main__":
    test_indivisible_booking()
    test_financial_booking()
    test_provisional_booking()
    test_unrelated_reason()

    print("All booking terms parser tests passed.")
