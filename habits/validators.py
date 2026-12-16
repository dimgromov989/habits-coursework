from rest_framework import serializers


def validate_habit(attrs, instance, owner):
    def value(name, default=None):
        return attrs.get(name, getattr(instance, name, default))

    related = value("related_habit")
    reward = value("reward", "")
    pleasant = value("is_pleasant", False)
    if related and reward:
        raise serializers.ValidationError(
            "Выберите связанную привычку или вознаграждение.",
        )
    if pleasant and (related or reward):
        raise serializers.ValidationError(
            (
                "У приятной привычки не может быть "
                "вознаграждения или связанной привычки."
            ),
        )
    if related:
        if related.owner_id != owner.pk:
            raise serializers.ValidationError(
                {"related_habit": "Выберите свою привычку."}
            )
        if not related.is_pleasant or (instance and related.pk == instance.pk):
            raise serializers.ValidationError(
                {
                    "related_habit": (
                        "Связать можно только другую приятную " "привычку."
                    ),
                }
            )
    if instance and not pleasant and instance.reward_for.exists():
        raise serializers.ValidationError(
            {
                "is_pleasant": "Эта привычка используется как вознаграждение.",
            }
        )
