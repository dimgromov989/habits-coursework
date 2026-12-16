from datetime import datetime, timedelta

from django.utils import timezone


def first_reminder(at_time, now=None):
    now = now or timezone.now()
    local = timezone.localtime(now)
    candidate = timezone.make_aware(datetime.combine(local.date(), at_time))
    if candidate <= now:
        candidate = timezone.make_aware(
            datetime.combine(local.date() + timedelta(days=1), at_time),
        )
    return candidate


def following_reminder(habit, now):
    local_due = timezone.localtime(habit.next_reminder_at)
    local_now = timezone.localtime(now)
    days = max(0, (local_now.date() - local_due.date()).days)
    periods = days // habit.periodicity
    date = local_due.date() + timedelta(days=periods * habit.periodicity)
    candidate = timezone.make_aware(datetime.combine(date, habit.time))
    if candidate <= now:
        candidate = timezone.make_aware(
            datetime.combine(
                date + timedelta(days=habit.periodicity),
                habit.time,
            )
        )
    return candidate
