LIKE_ESCAPE = "\\"


def escape_like(value: str) -> str:
    """`value` as a literal LIKE/ILIKE pattern (no wildcards).

    Use with `escape=LIKE_ESCAPE`: without escaping, "%" and "_" typed by the
    user act as wildcards ("_" alone would match every row).
    """
    return (
        value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )


def contains_pattern(value: str) -> str:
    """LIKE/ILIKE pattern matching `value` literally anywhere in the string."""
    return f"%{escape_like(value)}%"
