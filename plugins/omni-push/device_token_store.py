"""Keeps the device tokens the Omni app registered, in the plugin's own data on the volume.

This module imports nothing from Hermes, so its tests run with plain Python.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any, Protocol

STATE_KEY = "device_tokens"
ENVIRONMENT_DEVELOPMENT = "development"
ENVIRONMENT_PRODUCTION = "production"
APNS_ENVIRONMENTS = (ENVIRONMENT_DEVELOPMENT, ENVIRONMENT_PRODUCTION)

# Apple's tokens are 64 hexadecimal characters today and Apple says the length may grow.
DEVICE_TOKEN_PATTERN = re.compile(r"[0-9a-f]{64,200}")

# Apple answers 410 with Unregistered or ExpiredToken, and 400 BadDeviceToken, for a token that will never work again.
REASONS_THAT_INVALIDATE_A_DEVICE_TOKEN = frozenset({"BadDeviceToken", "Unregistered", "ExpiredToken"})


class PluginStateStorage(Protocol):
    """The part of Hermes's `ctx.state` this store uses."""

    def get(self, key: str, default: Any = None) -> Any: ...

    def set(self, key: str, value: Any) -> None: ...


@dataclass(frozen=True)
class RegisteredDevice:
    device_token: str
    environment: str


def normalize_device_token(device_token: Any) -> str:
    normalized = str(device_token or "").strip().lower()
    if not DEVICE_TOKEN_PATTERN.fullmatch(normalized):
        raise ValueError("device_token must be the hexadecimal APNs device token")
    return normalized


def normalize_environment(environment: Any) -> str:
    normalized = str(environment or "").strip().lower()
    if normalized not in APNS_ENVIRONMENTS:
        raise ValueError("environment must be 'development' or 'production'")
    return normalized


def should_forget_device_token(apns_reason: str) -> bool:
    return apns_reason in REASONS_THAT_INVALIDATE_A_DEVICE_TOKEN


class DeviceTokenStore:
    def __init__(self, storage: PluginStateStorage) -> None:
        self._storage = storage
        self._lock = threading.Lock()

    def _read(self) -> dict[str, str]:
        stored = self._storage.get(STATE_KEY, {})
        if not isinstance(stored, dict):
            return {}
        return {token: environment for token, environment in stored.items() if environment in APNS_ENVIRONMENTS}

    def register(self, device_token: Any, environment: Any) -> RegisteredDevice:
        """Adds the token, or updates its environment when the same token registers again."""
        device = RegisteredDevice(normalize_device_token(device_token), normalize_environment(environment))
        with self._lock:
            devices = self._read()
            if devices.get(device.device_token) != device.environment:
                devices[device.device_token] = device.environment
                self._storage.set(STATE_KEY, devices)
        return device

    def unregister(self, device_token: Any) -> bool:
        """Removes the token and reports whether it was registered."""
        normalized = str(device_token or "").strip().lower()
        with self._lock:
            devices = self._read()
            if normalized not in devices:
                return False
            del devices[normalized]
            self._storage.set(STATE_KEY, devices)
        return True

    def list_devices(self) -> list[RegisteredDevice]:
        with self._lock:
            return [RegisteredDevice(token, environment) for token, environment in self._read().items()]
