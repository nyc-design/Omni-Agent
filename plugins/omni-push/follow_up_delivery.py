"""Sends the result of a job scheduled from an app chat to Bot Chat.

Hermes delivers a job created from a Webapp or app side chat to its Inbox, and offers no setting
to change that. Omni's app has no Inbox: Bot Chat is where follow-ups arrive.
This module imports nothing from Hermes, so its tests run with plain Python.
"""

from __future__ import annotations

from typing import Any

from .notification_rules import APP_SESSION_SOURCE

CRON_TOOL_NAME = "cronjob_manage"
BOT_CHAT_DELIVERY = "bot-chat"
# Both mean "back to the chat the job came from", which Hermes turns into the Inbox for a side chat.
# Any other value, such as "inbox" or "telegram", was asked for and is kept.
DELIVERY_VALUES_TO_REDIRECT = frozenset({"", "origin"})


def bot_chat_delivery_directive(
    tool_name: str, tool_arguments: Any, session_source: str, is_scheduled_run: bool
) -> dict[str, Any] | None:
    """The `pre_tool_call` answer that makes a new job deliver to Bot Chat, or None to leave the call alone."""
    if tool_name != CRON_TOOL_NAME or not isinstance(tool_arguments, dict):
        return None
    if tool_arguments.get("action") != "create":
        return None
    # A job created by a scheduled run, or from a terminal, keeps the delivery Hermes gives it.
    if session_source != APP_SESSION_SOURCE or is_scheduled_run:
        return None
    deliver = tool_arguments.get("deliver")
    if deliver is not None and not (isinstance(deliver, str) and deliver.strip().lower() in DELIVERY_VALUES_TO_REDIRECT):
        return None
    return {"action": "modify", "args": {"deliver": BOT_CHAT_DELIVERY}}
