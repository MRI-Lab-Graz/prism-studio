"""LimeSurvey answer codes: how the export shortens them, and the way back.

One implementation for both directions, so every code the export writes can be
translated back on import.
"""

import re

# LimeSurvey answer code limits:
# - Default limit is 5 characters (can be increased in LS settings, but we use 5 for compatibility)
# - Only alphanumeric characters allowed
LS_ANSWER_CODE_MAX_LENGTH = 5


def sanitize_answer_code(
    code: str, existing_codes: set, max_length: int = LS_ANSWER_CODE_MAX_LENGTH
) -> str:
    """
    Sanitize answer code for LimeSurvey compatibility.

    LimeSurvey answer codes have a 5-character limit by default.
    This function shortens long codes and ensures uniqueness within a question.

    Args:
        code: Original answer code (e.g., "corrected_glasses", "n/a")
        existing_codes: Set of already-used codes for this question (to avoid collisions)
        max_length: Maximum allowed length (default: 5)

    Returns:
        Sanitized unique code (e.g., "corgl", "na", "A1", "A2")
    """
    # Handle special cases
    if code == "n/a" or code == "N/A":
        result = "na"
        if result not in existing_codes:
            return result

    # Remove non-alphanumeric characters. A minus sign is not just punctuation:
    # without a letter for it, -3 would be exported as 3 and read back as 3.
    sanitized = re.sub(r"[^a-zA-Z0-9]", "", re.sub(r"^-(?=\d)", "N", code))

    # If short enough and unique, use as-is
    if len(sanitized) <= max_length:
        if sanitized not in existing_codes:
            return sanitized
        # Need to make unique
        for i in range(1, 100):
            candidate = f"{sanitized[: max_length - 1]}{i}"[:max_length]
            if candidate not in existing_codes:
                return candidate

    # For long codes, create abbreviated version
    # Try to keep meaningful parts: first chars + last chars
    if len(sanitized) > max_length:
        # Take first 3 chars + last 2 chars (or adjusted based on max_length)
        prefix_len = max_length - 2
        suffix_len = 2
        abbreviated = sanitized[:prefix_len] + sanitized[-suffix_len:]

        if abbreviated not in existing_codes:
            return abbreviated

        # If collision, use incremental suffix
        for i in range(1, 100):
            candidate = f"{sanitized[: max_length - 1]}{i}"[:max_length]
            if candidate not in existing_codes:
                return candidate

    # Fallback: generate unique code A1, A2, etc.
    for i in range(1, 1000):
        candidate = f"A{i}"
        if candidate not in existing_codes:
            return candidate

    return sanitized[:max_length]  # Last resort


def ls_answer_codes(codes) -> dict:
    """{code: the answer code the export writes}, for one question's codes in order."""
    used: set = set()
    out = {}
    for code in codes:
        out[code] = sanitize_answer_code(str(code), used)
        used.add(out[code])
    return out


def original_answer_code(value: str, levels: dict) -> str | None:
    """The ``levels`` key an imported value stands for, or None."""
    wanted = value.strip()
    lower = wanted.lower()
    for key in levels:
        if key.lower() == lower:
            return key
    if lower == "na":
        for key in ("n/a", "N/A"):
            if key in levels:
                return key
    codes = ls_answer_codes(levels)
    for key in codes:
        # a number never stands for another number's collision code ("1" -> "11"):
        # on a numeric scale that would let a typo pass as a valid answer
        if key.lstrip("-").replace(".", "", 1).isdigit():
            codes[key] = sanitize_answer_code(key, set())
    exact = [key for key, code in codes.items() if code == wanted]
    loose = [key for key, code in codes.items() if code.lower() == lower]
    return (exact + loose + [None])[0]
