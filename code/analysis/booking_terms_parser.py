
import re


class BookingTermsParser:

    INDIVISIBLE_PATTERN = re.compile(
        r"^Signed indivisible booking for the next flight:\s*"
        r"\$(\d+(?:\.\d{1,2})?)\s+total",
        re.IGNORECASE
    )

    FINANCE_PATTERN = re.compile(
        r"^Signed account finance terms for this full\s*"
        r"\$(\d+(?:\.\d{1,2})?)\s+booking\.\s*"
        r"Contribution is\s*"
        r"\$(\d+(?:\.\d{1,2})?)\s+per qualifying order",
        re.IGNORECASE
    )

    @classmethod
    def parse(cls, reason: str) -> dict:

        result = {
            "terms_type": "other",
            "booking_price_usd": None,
            "contribution_per_unit": None,
            "is_indivisible": False,
            "is_provisional": False
        }

        if not reason:
            return result

        reason = reason.strip()

        # Provisional terms must not be treated as signed terms.
        if "provisional" in reason.lower():
            result["is_provisional"] = True
            result["terms_type"] = "provisional"
            return result

        # Explicit signed indivisible booking.
        booking_match = cls.INDIVISIBLE_PATTERN.search(reason)

        if booking_match:
            result.update({
                "terms_type": "indivisible_booking",
                "booking_price_usd": float(booking_match.group(1)),
                "is_indivisible": True
            })

            return result

        # Explicit signed financial terms.
        finance_match = cls.FINANCE_PATTERN.search(reason)

        if finance_match:
            result.update({
                "terms_type": "financial_booking",
                "booking_price_usd": float(finance_match.group(1)),
                "contribution_per_unit": float(finance_match.group(2))
            })

            return result

        return result
