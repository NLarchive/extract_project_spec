"""Single source of the package and service version."""

VERSION = "0.1.0"


def require_release_tag(tag: str) -> None:
    """Reject release tags that do not match the package version."""
    if tag != f"v{VERSION}":
        raise ValueError(f"Release tag {tag!r} does not match package version v{VERSION}")
