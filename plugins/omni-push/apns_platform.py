"""Registers "apns" as a Hermes delivery platform, so a scheduled job can use `deliver: apns`."""

from __future__ import annotations

import importlib.util
from typing import Any, Callable

from .apns_sender import ApnsNotifier
from .notification_rules import scheduled_notification

PLATFORM_NAME = "apns"
# Hermes resolves a bare `deliver: apns` only when the platform has a home chat. Any value works,
# because a notification always goes to every registered device.
HOME_CHAT_IDENTIFIER = "devices"
HOME_CHAT_NAME = "Omni app"


def register_apns_platform(ctx: Any, notifier: ApnsNotifier, read_show_preview: Callable[[], bool]) -> None:
    from gateway.config import Platform
    from gateway.platforms.base import BasePlatformAdapter, SendResult

    class ApnsPlatformAdapter(BasePlatformAdapter):
        def __init__(self, platform_config: Any) -> None:
            super().__init__(config=platform_config, platform=Platform(PLATFORM_NAME))

        async def connect(self, *, is_reconnect: bool = False) -> bool:
            # Nothing stays connected to Apple: each notification is its own request.
            self._mark_connected()
            return True

        async def disconnect(self) -> None:
            self._mark_disconnected()

        async def send(
            self, chat_id: str, content: str, reply_to: str | None = None, metadata: dict[str, Any] | None = None
        ) -> Any:
            session_id = str((metadata or {}).get("session_id") or "")
            notification = scheduled_notification(session_id, content)
            if notification is None:
                return SendResult(success=False, error="the scheduled result is empty")
            accepted_count = await notifier.send_to_registered_devices(notification, read_show_preview())
            if accepted_count == 0:
                return SendResult(success=False, error="no registered device accepted the notification")
            return SendResult(success=True)

        async def get_chat_info(self, chat_id: str) -> dict[str, Any]:
            return {"name": HOME_CHAT_NAME, "type": "dm"}

    ctx.register_platform(
        name=PLATFORM_NAME,
        label="Omni app (APNs)",
        adapter_factory=lambda platform_config: ApnsPlatformAdapter(platform_config),
        check_fn=lambda: importlib.util.find_spec("kalyke") is not None,
        validate_config=lambda platform_config: True,
        is_connected=lambda platform_config: True,
        required_env=[],
        # Hermes calls this every few seconds, so it must stay cheap and silent.
        env_enablement_fn=lambda: {"home_channel": {"chat_id": HOME_CHAT_IDENTIFIER, "name": HOME_CHAT_NAME}},
        # One scheduled result is one notification; the preview is shortened in notification_rules.
        max_message_length=0,
        credential_exclusive=False,
    )
