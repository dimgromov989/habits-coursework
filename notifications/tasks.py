import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from habits.models import Habit
from .scheduling import following_reminder
from .services import TelegramError, send_reminder

logger = logging.getLogger(__name__)


@shared_task
def send_due_reminders():
    now = timezone.now()
    due = Habit.objects.filter(
        owner__is_active=True,
        owner__telegram_chat_id__isnull=False,
        next_reminder_at__lte=now,
    ).filter(Q(retry_at__isnull=True) | Q(retry_at__lte=now))
    ids = list(
        due.order_by("next_reminder_at", "pk").values_list(
            "pk",
            flat=True,
        )[: settings.REMINDER_BATCH_SIZE]
    )
    sent = 0
    skip_locked = connection.features.has_select_for_update_skip_locked
    for habit_id in ids:
        with transaction.atomic():
            habit = (
                due.select_for_update(
                    skip_locked=skip_locked,
                    of=("self",),
                )
                .select_related("owner", "related_habit")
                .filter(pk=habit_id)
                .first()
            )
            if habit is None:
                continue
            text = (
                f"Пора выполнить привычку: {habit.action}. "
                f"Время: {habit.time:%H:%M}. Место: {habit.place}. "
                f"На выполнение: {habit.duration} сек."
            )
            if habit.reward:
                text += f" Вознаграждение: {habit.reward}."
            elif habit.related_habit:
                text += f" После этого: {habit.related_habit.action}."
            try:
                send_reminder(habit.owner.telegram_chat_id, text)
            except TelegramError:
                habit.retry_at = now + timedelta(
                    seconds=settings.REMINDER_RETRY_SECONDS
                )
                habit.save(update_fields=["retry_at"])
                logger.warning(
                    "Telegram reminder failed for habit %s", habit.pk
                )
                continue
            habit.last_reminded_at = now
            habit.next_reminder_at = following_reminder(habit, now)
            habit.retry_at = None
            habit.save(
                update_fields=[
                    "last_reminded_at",
                    "next_reminder_at",
                    "retry_at",
                ]
            )
            sent += 1
    return sent
