"""Percentages in text for users and for the language model."""

import re

_PERCENTAGE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:%|percent\b|শতাংশ)", re.IGNORECASE)
_CERTAINTY = re.compile(
    r"\b(?:virtually|nearly|almost|absolutely|completely)\s+certain\b|\b(?:virtual|near)[\s-]certainty\b",
    re.IGNORECASE,
)


def format_percentage(percentage: float | None) -> str:
    """Write a percentage from 0 to 100, for example "91.2%".

    A confidence is stored this way already. An agreement ratio is stored as
    0 to 1, so the caller multiplies it by 100. A value just below 100 is
    never rounded up, because "100%" would claim certainty.
    """
    value = min(max(percentage or 0.0, 0.0), 100.0)
    rounded = round(value, 2)
    if rounded == 100 and value < 100:
        rounded = 99.99
    return f"{float(rounded)}%"


def overstates_confidence(text: str) -> bool:
    """Whether `text` names more than 100% or calls a result virtually certain."""
    percentages = (float(number.replace(",", "")) for number in _PERCENTAGE.findall(text))
    return any(number > 100 for number in percentages) or bool(_CERTAINTY.search(text))
