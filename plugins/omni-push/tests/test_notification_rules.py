import unittest

import plugin_package  # noqa: F401 - makes the plugin importable as omni_push
from omni_push.notification_rules import (
    PREVIEW_CHARACTER_LIMIT,
    Notification,
    SessionFacts,
    build_apns_payload,
    prompt_notification,
    reply_notification,
    scheduled_notification,
    shorten_to_preview,
)

SESSION_ID = "local-0123456789abcdef"


def session_facts(**overrides):
    facts = {
        "viewer_count": 0,
        "session_source": "gui",
        "is_scheduled_run": False,
        "is_delegated_child": False,
        "is_forked_session": False,
    }
    facts.update(overrides)
    return SessionFacts(**facts)


class ReplyNotificationTests(unittest.TestCase):
    def test_notifies_when_nobody_watches_the_conversation(self):
        notification = reply_notification(SESSION_ID, "The report is ready.", session_facts())
        self.assertEqual(notification, Notification("reply", SESSION_ID, "The report is ready."))

    def test_stays_quiet_when_a_client_watches_the_conversation(self):
        self.assertIsNone(reply_notification(SESSION_ID, "The report is ready.", session_facts(viewer_count=1)))

    def test_stays_quiet_for_a_terminal_session(self):
        self.assertIsNone(reply_notification(SESSION_ID, "Done.", session_facts(session_source="cli")))

    def test_notifies_for_the_bot_chat_turn_that_answers_a_delivered_job_result(self):
        # Hermes runs that turn in Bot Chat itself, outside the scheduled run, so it is an ordinary app reply.
        facts = session_facts(is_scheduled_run=False)
        notification = reply_notification(SESSION_ID, "Your bank reminder: call before noon.", facts)
        self.assertEqual(notification, Notification("reply", SESSION_ID, "Your bank reminder: call before noon."))

    def test_stays_quiet_for_a_scheduled_run_because_cron_delivery_notifies(self):
        self.assertIsNone(reply_notification(SESSION_ID, "Done.", session_facts(is_scheduled_run=True)))

    def test_stays_quiet_for_a_delegated_child_and_for_a_fork(self):
        self.assertIsNone(reply_notification(SESSION_ID, "Done.", session_facts(is_delegated_child=True)))
        self.assertIsNone(reply_notification(SESSION_ID, "Done.", session_facts(is_forked_session=True)))

    def test_stays_quiet_for_an_empty_reply_or_a_missing_session(self):
        self.assertIsNone(reply_notification(SESSION_ID, "  \n ", session_facts()))
        self.assertIsNone(reply_notification("", "Done.", session_facts()))


class PromptNotificationTests(unittest.TestCase):
    def test_an_approval_request_notifies_as_approval(self):
        notification = prompt_notification(SESSION_ID, "approval", "rm -rf build", session_facts())
        self.assertEqual(notification, Notification("approval", SESSION_ID, "rm -rf build"))

    def test_a_clarifying_question_notifies_as_question(self):
        notification = prompt_notification(SESSION_ID, "clarify", "Which branch?", session_facts())
        self.assertEqual(notification, Notification("question", SESSION_ID, "Which branch?"))

    def test_stays_quiet_when_a_client_can_already_answer(self):
        self.assertIsNone(prompt_notification(SESSION_ID, "approval", "rm -rf build", session_facts(viewer_count=2)))

    def test_ignores_other_prompt_kinds(self):
        self.assertIsNone(prompt_notification(SESSION_ID, "sudo", "Password", session_facts()))


class ScheduledNotificationTests(unittest.TestCase):
    def test_removes_the_wrapper_hermes_adds_to_a_scheduled_result(self):
        wrapped = (
            "Cronjob Response: morning-summary\n(job_id: 87c80b142ff2)\n-------------\n\n"
            "Three new emails.\n\n"
            'To stop or manage this job, send me a new message (e.g. "stop reminder morning-summary").'
        )
        self.assertEqual(
            scheduled_notification(SESSION_ID, wrapped), Notification("scheduled", SESSION_ID, "Three new emails.")
        )

    def test_keeps_a_result_that_has_no_wrapper(self):
        self.assertEqual(
            scheduled_notification("", "Three new emails."), Notification("scheduled", "", "Three new emails.")
        )

    def test_an_empty_result_sends_nothing(self):
        self.assertIsNone(scheduled_notification(SESSION_ID, ""))


class PreviewTests(unittest.TestCase):
    def test_collapses_whitespace(self):
        self.assertEqual(shorten_to_preview("First line.\n\n  Second   line."), "First line. Second line.")

    def test_cuts_a_long_text_at_a_word_boundary(self):
        preview = shorten_to_preview("word " * 100)
        self.assertLessEqual(len(preview), PREVIEW_CHARACTER_LIMIT)
        self.assertTrue(preview.endswith("word…"))


class ApnsPayloadTests(unittest.TestCase):
    def test_payload_with_preview(self):
        payload = build_apns_payload(Notification("reply", SESSION_ID, "The report is ready."), show_preview=True)
        self.assertEqual(
            payload,
            {
                "aps": {
                    "alert": {"title": "Omni", "body": "The report is ready."},
                    "sound": "default",
                    "thread-id": SESSION_ID,
                },
                "session_id": SESSION_ID,
                "kind": "reply",
            },
        )

    def test_payload_without_preview_never_contains_the_text(self):
        expected_bodies = {
            "reply": "Omni replied.",
            "approval": "Omni needs your approval.",
            "question": "Omni has a question for you.",
            "scheduled": "A scheduled task finished.",
        }
        for kind, expected_body in expected_bodies.items():
            payload = build_apns_payload(Notification(kind, SESSION_ID, "secret text"), show_preview=False)
            self.assertEqual(payload["aps"]["alert"], {"title": "Omni", "body": expected_body})
            self.assertNotIn("secret text", str(payload))
            self.assertEqual(payload["kind"], kind)

    def test_payload_without_a_session_has_no_thread_and_no_session_field(self):
        payload = build_apns_payload(Notification("scheduled", "", "Three new emails."), show_preview=True)
        self.assertNotIn("thread-id", payload["aps"])
        self.assertNotIn("session_id", payload)


if __name__ == "__main__":
    unittest.main()
