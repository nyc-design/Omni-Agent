"""Omni app integration: connects the notification rules and the follow-up rule to Hermes hooks, RPC and cron delivery."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

SHOW_PREVIEW_SETTING = "show_preview"


def register(ctx: Any) -> None:
    from agent.secret_scope import get_secret

    from .apns_credentials import missing_variables, read_apns_credentials
    from .apns_platform import register_apns_platform
    from .apns_sender import ApnsNotifier, create_kalyke_client_factory, create_kalyke_delivery_settings
    from .device_token_store import DeviceTokenStore
    from .follow_up_delivery import bot_chat_delivery_directive
    from .notification_rules import Notification, SessionFacts, prompt_notification, reply_notification

    def on_tool_call(tool_name: str = "", args: Any = None, **_: Any) -> dict[str, Any] | None:
        return bot_chat_delivery_directive(
            tool_name, args, ctx.session_source(), ctx.current_cron_execution() is not None
        )

    # Registered before the credential check: follow-ups belong in Bot Chat with or without notifications.
    ctx.register_hook("pre_tool_call", on_tool_call)

    credentials = read_apns_credentials(get_secret)
    if credentials is None:
        logger.warning(
            "omni-push: no notifications will be sent, because these environment variables are missing: %s",
            ", ".join(missing_variables(get_secret)),
        )
        return
    if importlib.util.find_spec("kalyke") is None:
        logger.warning("omni-push: no notifications will be sent, because the kalyke-apns package is not installed")
        return

    device_token_store = DeviceTokenStore(ctx.state)
    notifier = ApnsNotifier(
        device_token_store,
        create_kalyke_client_factory(credentials),
        lambda: create_kalyke_delivery_settings(credentials.topic),
    )

    def read_show_preview() -> bool:
        return bool(ctx.get_config(SHOW_PREVIEW_SETTING, True))

    def read_session_facts() -> SessionFacts:
        return SessionFacts(
            viewer_count=len(ctx.session_viewers()),
            session_source=ctx.session_source(),
            is_scheduled_run=ctx.current_cron_execution() is not None,
            is_delegated_child=ctx.in_delegated_child(),
            is_forked_session=bool(ctx.fork_origin()),
        )

    def send_in_background(notification: Notification | None) -> None:
        if notification is None:
            return
        show_preview = read_show_preview()

        def send() -> None:
            try:
                asyncio.run(notifier.send_to_registered_devices(notification, show_preview))
            except Exception:  # noqa: BLE001 - a failed notification must never disturb a conversation
                logger.warning("omni-push: sending a %s notification failed", notification.kind, exc_info=True)

        # Hermes calls hooks on the thread that runs the conversation, which must not wait for Apple.
        threading.Thread(target=send, name="omni-push-send", daemon=True).start()

    def on_reply_finished(session_id: str = "", assistant_response: str = "", **_: Any) -> None:
        send_in_background(reply_notification(session_id, assistant_response, read_session_facts()))

    def on_waiting_for_the_user(kind: str = "", session_id: str = "", prompt: str = "", **_: Any) -> None:
        send_in_background(prompt_notification(session_id, kind, prompt, read_session_facts()))

    def register_device(params: dict[str, Any], **_: Any) -> dict[str, Any]:
        device = device_token_store.register(params.get("device_token"), params.get("environment"))
        return {"registered": True, "environment": device.environment}

    def unregister_device(params: dict[str, Any], **_: Any) -> dict[str, Any]:
        return {"unregistered": device_token_store.unregister(params.get("device_token"))}

    ctx.register_hook("post_llm_call", on_reply_finished)
    ctx.register_hook("on_human_input_request", on_waiting_for_the_user)
    ctx.register_rpc("device.register", register_device)
    ctx.register_rpc("device.unregister", unregister_device)
    register_apns_platform(ctx, notifier, read_show_preview)
