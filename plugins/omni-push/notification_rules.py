"""Decides when Omni notifies the phone and what the notification contains.

This module imports nothing from Hermes, so its tests run with plain Python.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

NOTIFICATION_TITLE = "Omni"
PREVIEW_CHARACTER_LIMIT = 180

KIND_REPLY = "reply"
KIND_APPROVAL = "approval"
KIND_QUESTION = "question"
KIND_SCHEDULED = "scheduled"

# Hermes labels a conversation started by the Webapp or the Omni app "gui".
# Terminal sessions and scheduled runs carry other labels and have no screen in the app.
APP_SESSION_SOURCE = "gui"

TEXT_WITHOUT_PREVIEW = {
    KIND_REPLY: "Omni replied.",
    KIND_APPROVAL: "Omni needs your approval.",
    KIND_QUESTION: "Omni has a question for you.",
    KIND_SCHEDULED: "A scheduled task finished.",
}

# Hermes calls an approval request "approval" and a clarifying question "clarify".
NOTIFICATION_KIND_BY_PROMPT_KIND = {"approval": KIND_APPROVAL, "clarify": KIND_QUESTION}

# Hermes wraps a scheduled result in a header that names the job and a footer on how to stop it.
SCHEDULED_RESULT_WRAPPER = re.compile(
    r"Cronjob Response: (?P<job_name>[^\n]*)\n"
    r"\(job_id: [^\n)]+\)\n-{13}\n\n(?P<result>.*?)"
    r"(?:\n\nTo stop or manage this job, send me a new message \(e\.g\. [^\n]*\)\.)?",
    re.DOTALL,
)


@dataclass(frozen=True)
class SessionFacts:
    """What Hermes reports about the conversation a hook was called for."""

    viewer_count: int
    session_source: str
    is_scheduled_run: bool
    is_delegated_child: bool
    is_forked_session: bool


@dataclass(frozen=True)
class Notification:
    kind: str
    session_id: str
    preview_text: str


def shorten_to_preview(text: str) -> str:
    """Collapses whitespace and cuts the text at a word boundary within the preview limit."""
    single_line = " ".join(str(text).split())
    if len(single_line) <= PREVIEW_CHARACTER_LIMIT:
        return single_line
    cut = single_line[: PREVIEW_CHARACTER_LIMIT - 1]
    last_space = cut.rfind(" ")
    if last_space > PREVIEW_CHARACTER_LIMIT // 2:
        cut = cut[:last_space]
    return cut.rstrip() + "…"


def _is_unwatched_app_conversation(session_id: str, facts: SessionFacts) -> bool:
    return (
        bool(session_id)
        and facts.viewer_count == 0
        and facts.session_source == APP_SESSION_SOURCE
        and not facts.is_scheduled_run
    )


def reply_notification(session_id: str, assistant_response: str, facts: SessionFacts) -> Notification | None:
    """A finished reply notifies only when no client has that conversation open."""
    if not _is_unwatched_app_conversation(session_id, facts):
        return None
    # A delegated child or a fork finishes inside another turn; only the outer reply is for the user.
    if facts.is_delegated_child or facts.is_forked_session:
        return None
    preview_text = shorten_to_preview(assistant_response or "")
    if not preview_text:
        return None
    return Notification(kind=KIND_REPLY, session_id=session_id, preview_text=preview_text)


def prompt_notification(session_id: str, prompt_kind: str, prompt_text: str, facts: SessionFacts) -> Notification | None:
    """An approval request or a clarifying question notifies when nobody is there to answer it."""
    notification_kind = NOTIFICATION_KIND_BY_PROMPT_KIND.get(prompt_kind)
    if notification_kind is None or not _is_unwatched_app_conversation(session_id, facts):
        return None
    return Notification(
        kind=notification_kind, session_id=session_id, preview_text=shorten_to_preview(prompt_text or "")
    )


def scheduled_notification(session_id: str, delivery_content: str) -> Notification | None:
    """A scheduled job that delivers to this plugin always notifies, because the job asked for it."""
    wrapped = SCHEDULED_RESULT_WRAPPER.fullmatch(str(delivery_content or ""))
    result_text = wrapped["result"] if wrapped else str(delivery_content or "")
    preview_text = shorten_to_preview(result_text)
    if not preview_text:
        return None
    return Notification(kind=KIND_SCHEDULED, session_id=session_id or "", preview_text=preview_text)


def build_apns_payload(notification: Notification, show_preview: bool) -> dict[str, Any]:
    """The JSON body Apple's push service expects, with the fields the app reads when it is tapped."""
    body = notification.preview_text if show_preview and notification.preview_text else TEXT_WITHOUT_PREVIEW[notification.kind]
    aps: dict[str, Any] = {"alert": {"title": NOTIFICATION_TITLE, "body": body}, "sound": "default"}
    payload: dict[str, Any] = {"aps": aps, "kind": notification.kind}
    if notification.session_id:
        # iOS groups notifications that share a thread-id, so each conversation gets one group.
        aps["thread-id"] = notification.session_id
        payload["session_id"] = notification.session_id
    return payload
