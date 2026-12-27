"""HTTP client used by the Streamlit UI to talk to the scouting API."""

from scoutai.ui.client import APIError, ScoutAPIClient

__all__ = ["APIError", "ScoutAPIClient"]
