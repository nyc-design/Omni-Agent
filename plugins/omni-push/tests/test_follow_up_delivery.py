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

    def test_a_job_that_delivers_to_its_origin_goes_to_bot_chat(self):
        for deliver in ("origin", "Origin ", ""):
            with self.subTest(deliver=deliver):
                arguments = create_arguments(deliver=deliver)
                self.assertEqual(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False), TO_BOT_CHAT)

    def test_a_delivery_the_user_asked_for_is_kept(self):
        for deliver in ("inbox", "telegram", "apns", "bot-chat", "origin,apns", ["origin"]):
            with self.subTest(deliver=deliver):
                arguments = create_arguments(deliver=deliver)
                self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False))

    def test_only_a_new_job_is_changed(self):
        for action in ("update", "run", "list", None):
            with self.subTest(action=action):
                arguments = create_arguments(action=action)
                self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", arguments, "gui", False))

    def test_a_job_from_a_terminal_or_a_scheduled_run_is_left_alone(self):
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "cli", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", create_arguments(), "gui", True))

    def test_other_tools_are_left_alone(self):
        self.assertIsNone(bot_chat_delivery_directive("terminal", {"command": "ls"}, "gui", False))
        self.assertIsNone(bot_chat_delivery_directive("cronjob_manage", "not a dictionary", "gui", False))


if __name__ == "__main__":
    unittest.main()
