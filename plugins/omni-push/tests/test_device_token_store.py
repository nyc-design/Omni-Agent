import unittest

import plugin_package  # noqa: F401 - makes the plugin importable as omni_push
from omni_push.device_token_store import DeviceTokenStore, RegisteredDevice, should_forget_device_token

DEVICE_TOKEN = "ab" * 32
OTHER_DEVICE_TOKEN = "cd" * 32


class InMemoryStateStorage:
    def __init__(self):
        self.values = {}
        self.write_count = 0

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value
        self.write_count += 1


class DeviceTokenStoreTests(unittest.TestCase):
    def setUp(self):
        self.storage = InMemoryStateStorage()
        self.store = DeviceTokenStore(self.storage)

    def test_registers_a_token_with_its_environment(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.assertEqual(self.store.list_devices(), [RegisteredDevice(DEVICE_TOKEN, "development")])

    def test_accepts_upper_case_and_stores_lower_case(self):
        self.store.register(DEVICE_TOKEN.upper(), "Production")
        self.assertEqual(self.store.list_devices(), [RegisteredDevice(DEVICE_TOKEN, "production")])

    def test_registering_the_same_token_again_keeps_one_entry_and_writes_once(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(DEVICE_TOKEN, "development")
        self.assertEqual(len(self.store.list_devices()), 1)
        self.assertEqual(self.storage.write_count, 1)

    def test_registering_again_with_another_environment_replaces_the_environment(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(DEVICE_TOKEN, "production")
        self.assertEqual(self.store.list_devices(), [RegisteredDevice(DEVICE_TOKEN, "production")])

    def test_keeps_several_devices(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(OTHER_DEVICE_TOKEN, "production")
        self.assertEqual(len(self.store.list_devices()), 2)

    def test_unregister_removes_only_that_token(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(OTHER_DEVICE_TOKEN, "production")
        self.assertTrue(self.store.unregister(DEVICE_TOKEN))
        self.assertEqual(self.store.list_devices(), [RegisteredDevice(OTHER_DEVICE_TOKEN, "production")])

    def test_unregistering_an_unknown_token_reports_false(self):
        self.assertFalse(self.store.unregister(DEVICE_TOKEN))

    def test_rejects_a_token_that_is_not_hexadecimal(self):
        for invalid_token in ("", "not-a-token", "ab" * 10, None, "zz" * 32):
            with self.assertRaises(ValueError):
                self.store.register(invalid_token, "development")

    def test_rejects_an_unknown_environment(self):
        for invalid_environment in ("", "sandbox", None):
            with self.assertRaises(ValueError):
                self.store.register(DEVICE_TOKEN, invalid_environment)

    def test_survives_a_new_store_on_the_same_storage(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.assertEqual(DeviceTokenStore(self.storage).list_devices(), [RegisteredDevice(DEVICE_TOKEN, "development")])

    def test_ignores_stored_data_of_an_unexpected_shape(self):
        self.storage.values["device_tokens"] = ["unexpected"]
        self.assertEqual(self.store.list_devices(), [])


class InvalidTokenReasonTests(unittest.TestCase):
    def test_forgets_a_token_for_the_reasons_that_mean_it_is_no_longer_valid(self):
        for reason in ("BadDeviceToken", "Unregistered", "ExpiredToken"):
            self.assertTrue(should_forget_device_token(reason))

    def test_keeps_a_token_for_reasons_that_are_about_the_server_or_the_request(self):
        for reason in ("TooManyRequests", "InvalidProviderToken", "DeviceTokenNotForTopic", "ConnectError"):
            self.assertFalse(should_forget_device_token(reason))


if __name__ == "__main__":
    unittest.main()
