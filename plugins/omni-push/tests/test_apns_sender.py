import asyncio
import unittest

import plugin_package  # noqa: F401 - makes the plugin importable as omni_push
from omni_push.apns_credentials import missing_variables, read_apns_credentials
from omni_push.apns_sender import ApnsNotifier, ReusedProviderToken
from omni_push.device_token_store import DeviceTokenStore, RegisteredDevice
from omni_push.notification_rules import Notification
from test_device_token_store import DEVICE_TOKEN, OTHER_DEVICE_TOKEN, InMemoryStateStorage

COMPLETE_ENVIRONMENT = {
    "HERMES_PROVIDER_APNS_API_KEY": "-----BEGIN PRIVATE KEY-----\\nabc\\n-----END PRIVATE KEY-----",
    "OMNI_PUSH_APNS_KEY_ID": " KEYID12345 ",
    "OMNI_PUSH_APNS_TEAM_ID": "TEAMID1234",
    "OMNI_PUSH_APNS_TOPIC": "com.example.omni",
}


class BadDeviceToken(Exception):
    """Stands in for the kalyke exception of the same name."""


class TooManyRequests(Exception):
    """Stands in for the kalyke exception of the same name."""


class RecordingApnsClient:
    def __init__(self, environment, sent_messages, errors_by_device_token):
        self.environment = environment
        self.sent_messages = sent_messages
        self.errors_by_device_token = errors_by_device_token

    async def send_message(self, device_token, payload, apns_config):
        if device_token in self.errors_by_device_token:
            raise self.errors_by_device_token[device_token]
        self.sent_messages.append((self.environment, device_token, payload, apns_config))
        return "apns-id"


class ApnsCredentialsTests(unittest.TestCase):
    def test_reads_all_values_and_restores_the_line_breaks_of_the_key(self):
        credentials = read_apns_credentials(COMPLETE_ENVIRONMENT.get)
        self.assertEqual(credentials.key_contents, "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n")
        self.assertEqual(credentials.key_id, "KEYID12345")
        self.assertEqual(credentials.team_id, "TEAMID1234")
        self.assertEqual(credentials.topic, "com.example.omni")
        self.assertEqual(credentials.base_url_override, "")

    def test_reports_none_and_names_what_is_missing(self):
        incomplete = dict(COMPLETE_ENVIRONMENT, OMNI_PUSH_APNS_TOPIC=" ")
        del incomplete["HERMES_PROVIDER_APNS_API_KEY"]
        self.assertIsNone(read_apns_credentials(incomplete.get))
        self.assertEqual(missing_variables(incomplete.get), ["HERMES_PROVIDER_APNS_API_KEY", "OMNI_PUSH_APNS_TOPIC"])

    def test_the_text_form_of_the_credentials_does_not_contain_the_key(self):
        self.assertNotIn("PRIVATE KEY", repr(read_apns_credentials(COMPLETE_ENVIRONMENT.get)))


class ReusedProviderTokenTests(unittest.TestCase):
    def test_keeps_one_token_until_the_lifetime_has_passed(self):
        current_time = [1000.0]
        created_tokens = []

        def create_provider_token():
            created_tokens.append(f"token-{len(created_tokens) + 1}")
            return created_tokens[-1]

        provider_token = ReusedProviderToken(create_provider_token, 2400, lambda: current_time[0])
        self.assertEqual(provider_token.current(), "token-1")
        current_time[0] += 2399
        self.assertEqual(provider_token.current(), "token-1")
        current_time[0] += 1
        self.assertEqual(provider_token.current(), "token-2")


class ApnsNotifierTests(unittest.TestCase):
    def setUp(self):
        self.store = DeviceTokenStore(InMemoryStateStorage())
        self.sent_messages = []
        self.errors_by_device_token = {}
        self.notifier = ApnsNotifier(
            self.store,
            lambda environment: RecordingApnsClient(environment, self.sent_messages, self.errors_by_device_token),
            lambda: "delivery-settings",
        )
        self.notification = Notification("reply", "local-1", "The report is ready.")

    def send(self):
        return asyncio.run(self.notifier.send_to_registered_devices(self.notification, True))

    def test_sends_to_every_device_through_the_client_of_its_environment(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(OTHER_DEVICE_TOKEN, "production")
        self.assertEqual(self.send(), 2)
        self.assertEqual(
            [(environment, device_token) for environment, device_token, _, _ in self.sent_messages],
            [("development", DEVICE_TOKEN), ("production", OTHER_DEVICE_TOKEN)],
        )
        self.assertEqual(self.sent_messages[0][2]["aps"]["alert"]["body"], "The report is ready.")
        self.assertEqual(self.sent_messages[0][3], "delivery-settings")

    def test_sends_nothing_when_no_device_is_registered(self):
        self.assertEqual(self.send(), 0)

    def test_removes_a_token_apple_reports_as_invalid_and_still_sends_to_the_others(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.store.register(OTHER_DEVICE_TOKEN, "production")
        self.errors_by_device_token[DEVICE_TOKEN] = BadDeviceToken()
        self.assertEqual(self.send(), 1)
        self.assertEqual(self.store.list_devices(), [RegisteredDevice(OTHER_DEVICE_TOKEN, "production")])

    def test_keeps_a_token_when_the_failure_is_not_about_the_token(self):
        self.store.register(DEVICE_TOKEN, "development")
        self.errors_by_device_token[DEVICE_TOKEN] = TooManyRequests()
        with self.assertLogs("omni_push.apns_sender", level="WARNING") as captured_logs:
            self.assertEqual(self.send(), 0)
        self.assertIn("TooManyRequests", captured_logs.output[0])
        self.assertEqual(len(self.store.list_devices()), 1)


if __name__ == "__main__":
    unittest.main()
