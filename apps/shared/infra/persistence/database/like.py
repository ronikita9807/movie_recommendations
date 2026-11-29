LIKE_ESCAPE = "\\"


def contains_pattern(value: str) -> str:
    """LIKE/ILIKE pattern matching `value` literally anywhere in the string.

    Use with `escape=LIKE_ESCAPE`: without escaping, "%" and "_" typed by the
    user act as wildcards ("_" alone would match every row).
    """
    escaped = (
        value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"
