"""Sends the result of a job scheduled from the Omni app, Bot Chat included, to Bot Chat.

Hermes delivers a job created from a Webapp or app side chat to its Inbox, and offers no setting
to change that. Omni's app has no Inbox: Bot Chat is where follow-ups arrive.
This module imports nothing from Hermes, so its tests run with plain Python.
"""

from __future__ import annotations

from typing import Any

from .notification_rules import APP_SESSION_SOURCE

CRON_TOOL_NAME = "cronjob_manage"
BOT_CHAT_DELIVERY = "bot-chat"
# Both actions can set a job's destination. An update without "deliver" leaves the destination alone.
ACTIONS_THAT_SET_DELIVERY = frozenset({"create", "update"})
# Destinations the app never shows: "" and "origin" become the Inbox for a side chat, "inbox" is the
# Webapp's Inbox, and "local" only saves the result. A platform target such as "telegram:123" is kept.
DELIVERY_VALUES_TO_REDIRECT = frozenset({"", "origin", "inbox", "local"})


def _delivery_parts(deliver: Any) -> list[str] | None:
    """The comma-separated destinations of a `deliver` argument, or None for a value Hermes would reject."""
    if deliver is None:
        return [""]
    if isinstance(deliver, str):
        return [part.strip() for part in deliver.split(",")]
    if isinstance(deliver, list) and all(isinstance(part, str) for part in deliver):
        return [part.strip() for part in deliver] or [""]
    return None


def bot_chat_delivery_directive(
    tool_name: str, tool_arguments: Any, session_source: str, is_scheduled_run: bool
) -> dict[str, Any] | None:
    """The `pre_tool_call` answer that makes a job deliver to Bot Chat, or None to leave the call alone."""
    if tool_name != CRON_TOOL_NAME or not isinstance(tool_arguments, dict):
        return None
    action = tool_arguments.get("action")
    # Hermes trims and lowercases the action the same way before it picks one.
    action = action.strip().lower() if isinstance(action, str) else action
    if action not in ACTIONS_THAT_SET_DELIVERY:
        return None
    if action == "update" and tool_arguments.get("deliver") is None:
        return None
    # A job created by a scheduled run, or from a terminal, keeps the delivery Hermes gives it.
    if session_source != APP_SESSION_SOURCE or is_scheduled_run:
        return None
    parts = _delivery_parts(tool_arguments.get("deliver"))
    if parts is None or not any(part.lower() in DELIVERY_VALUES_TO_REDIRECT for part in parts):
        return None
    # "origin,telegram:123" becomes "bot-chat,telegram:123": the platform target stays next to Bot Chat.
    targets = [BOT_CHAT_DELIVERY if part.lower() in DELIVERY_VALUES_TO_REDIRECT else part for part in parts]
    return {"action": "modify", "args": {"deliver": ",".join(dict.fromkeys(targets))}}
