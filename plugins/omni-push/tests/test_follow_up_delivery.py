import unittest

import plugin_package  # noqa: F401 - makes the plugin importable as omni_push
from omni_push.follow_up_delivery import bot_chat_delivery_directive

TO_BOT_CHAT = {"action": "modify", "args": {"deliver": "bot-chat"}}


def create_arguments(**overrides):
    arguments = {"action": "create", "schedule": "in 30m", "prompt": "Remind me to call the bank."}
    arguments.update(overrides)
    return arguments


class BotChatDeliveryDirectiveTests(unittest.TestCase):
    def test_a_job_without_a_delivery_from_an_app_chat_goes_to_bot_chat(self):
        self.assertEqual(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "gui", False), TO_BOT_CHAT)

    def test_a_job_for_the_origin_the_inbox_or_local_goes_to_bot_chat(self):
        # Omni wrote "inbox" for reminders asked for in Bot Chat, and they never reached the phone.
        for deliver in ("origin", "Origin ", "", "inbox", "INBOX", "local", ["origin"], [], "inbox,origin"):
            with self.subTest(deliver=deliver):
                arguments = create_arguments(deliver=deliver)
                self.assertEqual(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False), TO_BOT_CHAT)

    def test_the_action_is_read_as_hermes_reads_it(self):
        arguments = create_arguments(action=" Create ", deliver="inbox")
        self.assertEqual(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False), TO_BOT_CHAT)

    def test_a_platform_target_is_kept(self):
        for deliver in ("telegram", "telegram:-1001234567890:17585", "apns", "all", "bot-chat", "bot-chat:work"):
            with self.subTest(deliver=deliver):
                arguments = create_arguments(deliver=deliver)
                self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False))

    def test_a_platform_target_next_to_the_inbox_is_kept_beside_bot_chat(self):
        cases = {"origin,apns": "bot-chat,apns", "inbox, telegram:42": "bot-chat,telegram:42", "bot-chat,local": "bot-chat"}
        for deliver, expected in cases.items():
            with self.subTest(deliver=deliver):
                arguments = create_arguments(deliver=deliver)
                self.assertEqual(
                    bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False),
                    {"action": "modify", "args": {"deliver": expected}},
                )

    def test_an_update_that_moves_a_job_to_the_inbox_goes_to_bot_chat(self):
        arguments = {"action": "update", "job_id": "518515f1ac2d", "deliver": "inbox"}
        self.assertEqual(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False), TO_BOT_CHAT)

    def test_an_update_without_a_destination_keeps_the_jobs_destination(self):
        arguments = {"action": "update", "job_id": "518515f1ac2d", "schedule": "every day at 9"}
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False))

    def test_other_actions_are_left_alone(self):
        for action in ("run", "list", "remove", None):
            with self.subTest(action=action):
                arguments = create_arguments(action=action)
                self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False))

    def test_a_job_from_a_terminal_or_a_scheduled_run_is_left_alone(self):
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "cli", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "gui", True))
        inbox_job = create_arguments(deliver="inbox")
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", inbox_job, "cli", False))

    def test_other_tools_are_left_alone(self):
        self.assertIsNone(bot_chat_delivery_directive("terminal", {"command": "ls"}, "gui", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", "not a dictionary", "gui", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(deliver=42), "gui", False))


if __name__ == "__main__":
    unittest.main()
