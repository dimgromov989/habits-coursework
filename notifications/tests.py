from datetime import datetime, time, timedelta
from unittest.mock import patch

import requests
from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from config import celery_app
from habits.models import Habit
from .scheduling import first_reminder, following_reminder
from .services import TelegramError, send_reminder
from .tasks import send_due_reminders


@override_settings(TELEGRAM_BOT_TOKEN="test-token")
class TelegramTests(TestCase):
    @patch("notifications.services.requests.post")
    def test_parameters_and_json_result(self, post):
        post.return_value.json.return_value = {
            "ok": True,
            "result": {"message_id": 1},
        }
        self.assertEqual(send_reminder(123, "Read"), {"message_id": 1})
        post.assert_called_once_with(
            f"{settings.TELEGRAM_API_URL}/bottest-token/sendMessage",
            json={"chat_id": 123, "text": "Read"},
            timeout=settings.TELEGRAM_TIMEOUT,
        )

    @patch("notifications.services.requests.post")
    def test_api_http_timeout_and_invalid_json_failures(self, post):
        for response in ({"ok": False}, {"ok": True}, None):
            post.return_value.json.return_value = response
            with self.assertRaises(TelegramError):
                send_reminder(123, "Read")
        post.return_value.json.side_effect = ValueError("invalid")
        with self.assertRaises(TelegramError):
            send_reminder(123, "Read")
        for error in (requests.Timeout("token"), requests.HTTPError("token")):
            post.side_effect = error
            with self.assertRaises(TelegramError) as raised:
                send_reminder(123, "Read")
            self.assertNotIn("token", str(raised.exception))

    @override_settings(TELEGRAM_BOT_TOKEN="")
    def test_missing_token(self):
        with self.assertRaises(TelegramError):
            send_reminder(123, "Read")


@override_settings(TIME_ZONE="Europe/Moscow")
class ReminderTests(TestCase):
    def setUp(self):
        self.now = timezone.make_aware(datetime(2026, 12, 16, 10))
        self.user = User.objects.create_user(
            "alice",
            "alice@example.com",
            telegram_chat_id=123,
        )
        self.pleasant = Habit.objects.create(
            owner=self.user,
            place="Home",
            time=time(22),
            action="Bath",
            duration=120,
            is_pleasant=True,
            next_reminder_at=self.now + timedelta(hours=12),
        )
        self.habit = Habit.objects.create(
            owner=self.user,
            place="Park",
            time=time(10),
            action="Walk",
            duration=100,
            periodicity=3,
            reward="Tea",
            next_reminder_at=self.now,
        )

    def test_first_and_following_dates(self):
        before = first_reminder(time(11), self.now)
        after = first_reminder(time(9), self.now)
        self.assertEqual(before, self.now + timedelta(hours=1))
        self.assertEqual(after, self.now + timedelta(hours=23))
        self.assertEqual(
            following_reminder(self.habit, self.now),
            self.now + timedelta(days=3),
        )
        self.assertEqual(
            following_reminder(
                self.habit,
                self.now + timedelta(days=8),
            ),
            self.now + timedelta(days=9),
        )
        self.assertEqual(
            following_reminder(
                self.habit,
                self.now - timedelta(hours=1),
            ),
            self.now,
        )

    @patch("notifications.tasks.send_reminder")
    def test_send_due_once_and_preserve_interval(self, send):
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.apply().get(), 1)
            self.assertEqual(send_due_reminders.run(), 0)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0], 123)
        self.assertIn("Walk", send.call_args.args[1])
        self.assertIn("Tea", send.call_args.args[1])
        self.habit.refresh_from_db()
        self.assertEqual(self.habit.last_reminded_at, self.now)
        self.assertEqual(
            self.habit.next_reminder_at, self.now + timedelta(days=3)
        )

    @patch("notifications.tasks.send_reminder")
    def test_related_reward_and_missing_chat_or_inactive_owner(self, send):
        self.habit.reward = ""
        self.habit.related_habit = self.pleasant
        self.habit.save()
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 1)
        self.assertIn("Bath", send.call_args.args[1])
        self.user.telegram_chat_id = None
        self.user.save()
        Habit.objects.filter(pk=self.habit.pk).update(
            next_reminder_at=self.now
        )
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 0)
        self.user.telegram_chat_id = 123
        self.user.is_active = False
        self.user.save()
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 0)

    @patch(
        "notifications.tasks.send_reminder", side_effect=TelegramError("error")
    )
    def test_failure_retains_due_date_and_defers_retry(self, send):
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 0)
        self.habit.refresh_from_db()
        self.assertEqual(self.habit.next_reminder_at, self.now)
        self.assertIsNone(self.habit.last_reminded_at)
        self.assertEqual(
            self.habit.retry_at, self.now + timedelta(seconds=300)
        )
        send.reset_mock()
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 0)
        send.assert_not_called()
        send.side_effect = None
        with patch(
            "notifications.tasks.timezone.now",
            return_value=self.now + timedelta(seconds=300),
        ):
            self.assertEqual(send_due_reminders.run(), 1)
        self.habit.refresh_from_db()
        self.assertIsNone(self.habit.retry_at)

    def test_schedule_and_registered_tasks(self):
        celery_app.loader.import_default_modules()
        entry = celery_app.conf.beat_schedule["send-due-habit-reminders"]
        self.assertIn(entry["task"], celery_app.tasks)
        self.assertEqual(entry["schedule"], 60.0)
        self.assertEqual(celery_app.conf.timezone, settings.TIME_ZONE)

    @patch("notifications.tasks.send_reminder")
    def test_empty_reward_and_habit_changed_before_lock(self, send):
        Habit.objects.filter(pk=self.habit.pk).update(reward="")
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            self.assertEqual(send_due_reminders.run(), 1)
        Habit.objects.filter(pk=self.habit.pk).update(
            next_reminder_at=self.now
        )
        with patch("notifications.tasks.timezone.now", return_value=self.now):
            with patch(
                "django.db.models.query.QuerySet.first", return_value=None
            ):
                self.assertEqual(send_due_reminders.run(), 0)
