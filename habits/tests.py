from datetime import time, timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from .models import Habit


class HabitTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", "owner@example.com")
        self.other = User.objects.create_user("other", "other@example.com")
        self.pleasant = Habit.objects.create(
            owner=self.owner,
            place="Home",
            time=time(20),
            action="Bath",
            duration=120,
            is_pleasant=True,
        )
        self.habit = Habit.objects.create(
            owner=self.owner,
            place="Park",
            time=time(10),
            action="Walk",
            duration=100,
            reward="Tea",
            is_public=True,
        )
        self.url = f"/api/habits/{self.habit.pk}/"
        self.payload = {
            "place": "Home",
            "time": "09:00:00",
            "action": "Exercise",
            "duration": 120,
        }
        self.client.force_authenticate(self.owner)

    def test_owner_crud_and_server_controlled_fields(self):
        response = self.client.post(
            "/api/habits/",
            {
                **self.payload,
                "owner": self.other.pk,
                "next_reminder_at": "2000-01-01T00:00:00Z",
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["owner"], self.owner.pk)
        habit = Habit.objects.get(pk=response.data["id"])
        self.assertEqual(habit.periodicity, 1)
        self.assertGreater(habit.next_reminder_at, timezone.now())
        url = f"/api/habits/{habit.pk}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.put(url, self.payload).status_code, 200)
        self.assertEqual(
            self.client.patch(url, {"action": "Read"}).status_code, 200
        )
        habit.refresh_from_db()
        self.assertEqual(habit.action, "Read")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_ownership_guest_and_public_read_only_access(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/habits/").data["count"], 0)
        for method in (
            self.client.get,
            self.client.patch,
            self.client.put,
            self.client.delete,
        ):
            self.assertEqual(method(self.url).status_code, 404)
        public = self.client.get("/api/habits/public/")
        self.assertEqual(public.data["count"], 1)
        self.assertNotIn("telegram_chat_id", public.data["results"][0])
        self.assertEqual(
            self.client.post("/api/habits/public/", self.payload).status_code,
            405,
        )
        self.client.force_authenticate(None)
        self.assertEqual(
            self.client.get("/api/habits/public/").status_code, 200
        )
        self.assertEqual(self.client.get("/api/habits/").status_code, 401)
        self.assertEqual(
            self.client.post("/api/habits/", self.payload).status_code, 401
        )

    def test_limit_offset_pagination_has_five_items(self):
        for n in range(10):
            Habit.objects.create(
                owner=self.owner,
                place="Home",
                time=time(12),
                action=str(n),
                duration=1,
                is_public=True,
            )
        for url, count in (("/api/habits/", 12), ("/api/habits/public/", 11)):
            first = self.client.get(url).data
            self.assertEqual(first["count"], count)
            self.assertEqual(len(first["results"]), 5)
            self.assertIsNone(first["previous"])
            self.assertIn("offset=5", first["next"])
            second = self.client.get(url, {"offset": 5}).data
            self.assertIsNotNone(second["previous"])
            self.assertGreater(
                second["results"][0]["id"], first["results"][-1]["id"]
            )
            self.assertEqual(
                len(self.client.get(url, {"limit": 100}).data["results"]), 5
            )
            self.assertEqual(
                len(self.client.get(url, {"limit": 2}).data["results"]), 2
            )

    def test_all_invalid_habit_combinations_and_numeric_bounds(self):
        foreign = Habit.objects.create(
            owner=self.other,
            place="Home",
            time=time(20),
            action="Other",
            duration=1,
            is_pleasant=True,
        )
        invalid = (
            {"duration": 121},
            {"duration": 0},
            {"periodicity": 0},
            {"periodicity": 8},
            {"reward": "Tea", "related_habit": self.pleasant.pk},
            {"related_habit": self.habit.pk},
            {"related_habit": foreign.pk},
            {"is_pleasant": True, "reward": "Tea"},
            {"is_pleasant": True, "related_habit": self.pleasant.pk},
        )
        for extra in invalid:
            with self.subTest(extra=extra):
                response = self.client.post(
                    "/api/habits/", {**self.payload, **extra}
                )
                self.assertEqual(response.status_code, 400, response.data)
        for duration in (1, 120):
            self.assertEqual(
                self.client.post(
                    "/api/habits/",
                    {
                        **self.payload,
                        "duration": duration,
                        "periodicity": 7,
                    },
                ).status_code,
                201,
            )

    def test_partial_update_checks_existing_values_and_reverse_relations(self):
        self.assertEqual(
            self.client.patch(
                self.url,
                {
                    "related_habit": self.pleasant.pk,
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(self.url, {"is_pleasant": True}).status_code, 400
        )
        self.assertEqual(
            self.client.patch(
                self.url,
                {
                    "reward": "",
                    "related_habit": self.pleasant.pk,
                },
            ).status_code,
            200,
        )
        pleasant_url = f"/api/habits/{self.pleasant.pk}/"
        self.assertEqual(
            self.client.patch(
                pleasant_url, {"is_pleasant": False}
            ).status_code,
            400,
        )
        self.assertEqual(self.client.delete(pleasant_url).status_code, 400)
        self.assertEqual(
            self.client.patch(
                pleasant_url,
                {
                    "related_habit": self.pleasant.pk,
                },
            ).status_code,
            400,
        )

    def test_schedule_resets_only_when_time_or_periodicity_changes(self):
        due = timezone.now() - timedelta(days=1)
        Habit.objects.filter(pk=self.habit.pk).update(next_reminder_at=due)
        self.client.patch(self.url, {"place": "Yard"})
        self.habit.refresh_from_db()
        self.assertEqual(self.habit.next_reminder_at, due)
        self.client.patch(self.url, {"time": "23:59:00"})
        self.habit.refresh_from_db()
        self.assertGreater(self.habit.next_reminder_at, timezone.now())
        with patch(
            "habits.views.first_reminder", return_value=due + timedelta(days=3)
        ):
            self.client.patch(self.url, {"periodicity": 7})
        self.habit.refresh_from_db()
        self.assertEqual(self.habit.next_reminder_at, due + timedelta(days=3))

    def test_database_constraints_and_model_label(self):
        self.assertEqual(str(self.habit), "Walk")
        for value in (0, 121):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Habit.objects.filter(pk=self.habit.pk).update(duration=value)
