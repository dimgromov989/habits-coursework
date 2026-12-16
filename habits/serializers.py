from rest_framework import serializers

from .models import Habit
from .validators import validate_habit


class HabitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Habit
        fields = (
            "id",
            "owner",
            "place",
            "time",
            "action",
            "is_pleasant",
            "related_habit",
            "periodicity",
            "reward",
            "duration",
            "is_public",
            "next_reminder_at",
        )
        read_only_fields = ("id", "owner", "next_reminder_at")

    def validate(self, attrs):
        validate_habit(attrs, self.instance, self.context["request"].user)
        return attrs
