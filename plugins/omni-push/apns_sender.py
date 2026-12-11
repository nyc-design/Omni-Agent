"""Sends a notification to every registered device through Apple's push service, using kalyke."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Protocol

from .apns_credentials import ApnsCredentials
from .device_token_store import ENVIRONMENT_DEVELOPMENT, DeviceTokenStore, should_forget_device_token
from .notification_rules import Notification, build_apns_payload

logger = logging.getLogger(__name__)

# Apple rejects a provider token that changes more than once in 20 minutes or is older than 60 minutes.
PROVIDER_TOKEN_LIFETIME_SECONDS = 40 * 60


class ApnsClient(Protocol):
    async def send_message(self, device_token: str, payload: dict[str, Any], apns_config: Any) -> str: ...


class ReusedProviderToken:
    """Hands out one provider token until it is old enough that Apple allows a new one."""

    def __init__(
        self,
        create_provider_token: Callable[[], str],
        lifetime_seconds: float = PROVIDER_TOKEN_LIFETIME_SECONDS,
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._create_provider_token = create_provider_token
        self._lifetime_seconds = lifetime_seconds
        self._monotonic_clock = monotonic_clock
        self._lock = threading.Lock()
        self._provider_token = ""
        self._created_at = 0.0

    def current(self) -> str:
        with self._lock:
            now = self._monotonic_clock()
            if not self._provider_token or now - self._created_at >= self._lifetime_seconds:
                self._provider_token = self._create_provider_token()
                self._created_at = now
            return self._provider_token


def create_kalyke_client_factory(credentials: ApnsCredentials) -> Callable[[str], ApnsClient]:
    """Returns a function that gives the kalyke client for 'development' or 'production'."""
    from dataclasses import dataclass

    import jwt
    from kalyke import ApnsClient as KalykeApnsClient

    def create_provider_token() -> str:
        return jwt.encode(
            {"iss": credentials.team_id, "iat": int(time.time())},
            credentials.key_contents,
            algorithm="ES256",
            headers={"kid": credentials.key_id},
        )

    provider_token = ReusedProviderToken(create_provider_token)

    # kalyke reads the key from a file and signs a new provider token for every notification, and it has
    # no setting for the server address. This subclass keeps the key in memory, reuses the provider token
    # as Apple requires, and lets the integration test send to a server that records requests.
    @dataclass(frozen=True)
    class OmniApnsClient(KalykeApnsClient):
        base_url_override: str = ""

        @property
        def _base_url(self) -> str:
            return self.base_url_override or super()._base_url

        def _make_authorization(self) -> str:
            return provider_token.current()

    def client_for_environment(environment: str) -> ApnsClient:
        return OmniApnsClient(
            use_sandbox=environment == ENVIRONMENT_DEVELOPMENT,
            team_id=credentials.team_id,
            auth_key_id=credentials.key_id,
            auth_key_filepath="",
            base_url_override=credentials.base_url_override,
        )

    return client_for_environment


def create_kalyke_delivery_settings(topic: str) -> Any:
    from kalyke import ApnsConfig

    return ApnsConfig(topic=topic)


class ApnsNotifier:
    def __init__(
        self,
        device_token_store: DeviceTokenStore,
        client_for_environment: Callable[[str], ApnsClient],
        create_delivery_settings: Callable[[], Any],
    ) -> None:
        self._device_token_store = device_token_store
        self._client_for_environment = client_for_environment
        self._create_delivery_settings = create_delivery_settings

    async def send_to_registered_devices(self, notification: Notification, show_preview: bool) -> int:
        """Sends to every registered device and returns how many Apple accepted."""
        payload = build_apns_payload(notification, show_preview)
        accepted_count = 0
        for device in self._device_token_store.list_devices():
            try:
                await self._client_for_environment(device.environment).send_message(
                    device_token=device.device_token,
                    payload=payload,
                    apns_config=self._create_delivery_settings(),
                )
                accepted_count += 1
            except Exception as error:  # noqa: BLE001 - one failing device must not stop the others
                # kalyke raises an exception class named after Apple's reason, for example BadDeviceToken.
                apns_reason = type(error).__name__
                if should_forget_device_token(apns_reason):
                    self._device_token_store.unregister(device.device_token)
                    logger.info("omni-push: removed a device token that Apple reported as %s", apns_reason)
                else:
                    logger.warning("omni-push: Apple did not accept a %s notification: %s", notification.kind, apns_reason)
        return accepted_count
