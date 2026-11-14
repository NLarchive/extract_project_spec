"""Shared source line utilities."""

def line_number(content: str, offset: int) -> int:
    """Return the 1-based line containing an offset."""
    return content.count("\n", 0, offset) + 1

def unknown_ranges(entries):
    """Attach known start lines and unknown ends to regex results."""
    for entry in entries:
        entry["start_line"] = entry.get("line")
        entry["end_line"] = None
    return entries
