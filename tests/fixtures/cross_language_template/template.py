"""Template service module for parser parity tests."""

APP_NAME = "SpecExtractor"


class UserService:
    """Service for user operations."""

    def fetch_by_id(self, user_id: int) -> dict:
        """Fetch one user by id."""
        return {"id": user_id}


def normalize_input(raw: str) -> str:
    """Normalize raw user input."""
    return raw.strip().lower()
