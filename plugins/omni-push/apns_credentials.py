"""Reads the APNs credentials from the container environment.

This module imports nothing from Hermes, so its tests run with plain Python.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

# Hermes removes every HERMES_PROVIDER_<NAME>_API_KEY variable from the commands Omni runs,
# so the signing key must use this name. The other three values are identifiers, not secrets.
KEY_CONTENTS_VARIABLE = "HERMES_PROVIDER_APNS_API_KEY"
KEY_ID_VARIABLE = "OMNI_PUSH_APNS_KEY_ID"
TEAM_ID_VARIABLE = "OMNI_PUSH_APNS_TEAM_ID"
TOPIC_VARIABLE = "OMNI_PUSH_APNS_TOPIC"
BASE_URL_VARIABLE = "OMNI_PUSH_APNS_BASE_URL"

REQUIRED_VARIABLES = (KEY_CONTENTS_VARIABLE, KEY_ID_VARIABLE, TEAM_ID_VARIABLE, TOPIC_VARIABLE)


@dataclass(frozen=True)
class ApnsCredentials:
    key_contents: str
    key_id: str
    team_id: str
    topic: str
    # Empty in production. The integration test points this at a server that records requests.
    base_url_override: str

    def __repr__(self) -> str:
        return f"ApnsCredentials(key_id={self.key_id!r}, team_id={self.team_id!r}, topic={self.topic!r})"


def restore_line_breaks(key_contents: str) -> str:
    """An environment file often holds the key on one line with a literal backslash and n between lines."""
    if "\n" not in key_contents and "\\n" in key_contents:
        key_contents = key_contents.replace("\\n", "\n")
    return key_contents.strip() + "\n"


def missing_variables(read_variable: Callable[[str], str | None]) -> list[str]:
    return [name for name in REQUIRED_VARIABLES if not (read_variable(name) or "").strip()]


def read_apns_credentials(read_variable: Callable[[str], str | None]) -> ApnsCredentials | None:
    """Returns the credentials, or None when any required variable is missing or empty."""
    if missing_variables(read_variable):
        return None
    return ApnsCredentials(
        key_contents=restore_line_breaks(read_variable(KEY_CONTENTS_VARIABLE) or ""),
        key_id=(read_variable(KEY_ID_VARIABLE) or "").strip(),
        team_id=(read_variable(TEAM_ID_VARIABLE) or "").strip(),
        topic=(read_variable(TOPIC_VARIABLE) or "").strip(),
        base_url_override=(read_variable(BASE_URL_VARIABLE) or "").strip().rstrip("/"),
    )
