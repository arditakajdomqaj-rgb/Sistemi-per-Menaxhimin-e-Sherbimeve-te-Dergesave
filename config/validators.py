import re

from django.core.exceptions import ValidationError


def validate_phone_number(value):
    """Kontrollon formatin dhe numrin real te shifrave."""

    if not re.fullmatch(r"\+?[0-9 ]+", value):
        raise ValidationError(
            "Phone number contains invalid characters."
        )

    digits = re.sub(r"[^0-9]", "", value)

    if not 8 <= len(digits) <= 15:
        raise ValidationError(
            "Phone number must contain between 8 and 15 digits."
        )