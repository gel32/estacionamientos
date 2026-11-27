def format_clp(amount: int | float | None) -> str:
    """1234 -> '$1.234'"""
    if amount is None:
        return "—"
    return "$" + f"{int(round(amount)):,}".replace(",", ".")
