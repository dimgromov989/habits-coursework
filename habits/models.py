from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Habit(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="habits",
    )
    place = models.CharField(max_length=255)
    time = models.TimeField()
    action = models.CharField(max_length=255)
    is_pleasant = models.BooleanField(default=False)
    related_habit = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reward_for",
    )
    periodicity = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    reward = models.CharField(max_length=255, blank=True, default="")
    duration = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(120)],
    )
    is_public = models.BooleanField(default=False)
    next_reminder_at = models.DateTimeField(db_index=True, editable=False)
    retry_at = models.DateTimeField(null=True, blank=True)
    last_reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("pk",)
        constraints = [
            models.CheckConstraint(
                condition=Q(periodicity__gte=1, periodicity__lte=7),
                name="habit_periodicity_1_to_7",
            ),
            models.CheckConstraint(
                condition=Q(duration__gte=1, duration__lte=120),
                name="habit_duration_1_to_120",
            ),
            models.CheckConstraint(
                condition=Q(reward="") | Q(related_habit__isnull=True),
                name="habit_one_reward_type",
            ),
            models.CheckConstraint(
                condition=Q(is_pleasant=False)
                | Q(reward="", related_habit__isnull=True),
                name="pleasant_habit_without_reward",
            ),
        ]

    def __str__(self):
        return self.action

    def save(self, *args, **kwargs):
        if self.next_reminder_at is None:
            from notifications.scheduling import first_reminder

            self.next_reminder_at = first_reminder(self.time)
        super().save(*args, **kwargs)
