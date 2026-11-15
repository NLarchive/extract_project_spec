"""Text helpers."""


def slugify(text):
    """Lower-case text with dashes."""
    return text.strip().lower().replace(" ", "-")
