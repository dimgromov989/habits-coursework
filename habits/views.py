from django.db import transaction
from django.db.models.deletion import ProtectedError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from accounts.models import User
from config.schema import AUTH_ERROR, NOT_FOUND, VALIDATION_ERROR
from notifications.scheduling import first_reminder
from .models import Habit
from .serializers import HabitSerializer

ERRORS = {400: VALIDATION_ERROR, 401: AUTH_ERROR, 404: NOT_FOUND}


@extend_schema_view(
    list=extend_schema(
        summary="Мои привычки",
        description="Только свои привычки. По 5 записей.",
        responses={200: HabitSerializer(many=True), 401: AUTH_ERROR},
    ),
    retrieve=extend_schema(
        summary="Моя привычка", responses={200: HabitSerializer, **ERRORS}
    ),
    create=extend_schema(
        summary="Создать привычку",
        description=(
            "Владелец определяется по JWT. "
            "Периодичность 1–7 дней, длительность "
            "1–120 секунд. Вознаграждение и "
            "связанная привычка исключают друг "
            "друга. "
            "Связанная привычка должна быть своей и "
            "приятной. Время в таймзоне приложения."
        ),
        responses={
            201: HabitSerializer,
            400: VALIDATION_ERROR,
            401: AUTH_ERROR,
        },
    ),
    update=extend_schema(
        summary="Изменить свою привычку",
        responses={200: HabitSerializer, **ERRORS},
    ),
    partial_update=extend_schema(
        summary="Частично изменить привычку",
        description="Проверяются новые значения вместе с сохранёнными полями. "
        "Изменение time или periodicity пересчитывает следующее напоминание.",
        responses={200: HabitSerializer, **ERRORS},
    ),
    destroy=extend_schema(
        summary="Удалить свою привычку",
        description=(
            "Приятную привычку, используемую как " "награду, сначала отвяжите."
        ),
        responses={204: None, **ERRORS},
    ),
)
class HabitViewSet(viewsets.ModelViewSet):
    queryset = Habit.objects.all()
    serializer_class = HabitSerializer
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Habit.objects.none()
        if self.action == "public":
            return Habit.objects.filter(is_public=True)
        return Habit.objects.filter(owner=self.request.user)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        User.objects.select_for_update().get(pk=request.user.pk)
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        User.objects.select_for_update().get(pk=request.user.pk)
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(
            owner=self.request.user,
            next_reminder_at=first_reminder(serializer.validated_data["time"]),
        )

    def perform_update(self, serializer):
        habit = serializer.instance
        changed = any(
            key in serializer.validated_data
            and serializer.validated_data[key] != getattr(habit, key)
            for key in ("time", "periodicity")
        )
        if changed:
            serializer.save(
                next_reminder_at=first_reminder(
                    serializer.validated_data.get("time", habit.time),
                ),
                retry_at=None,
            )
        else:
            serializer.save()

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError as error:
            raise serializers.ValidationError(
                (
                    "Привычка используется как "
                    "вознаграждение. Сначала удалите связь."
                ),
            ) from error

    @extend_schema(
        summary="Публичные привычки",
        description=(
            "Общедоступные примеры привычек. По 5 записей. "
            "Эндпоинт предназначен для чтения, "
            "приватные данные профиля не "
            "возвращаются."
        ),
        responses={200: HabitSerializer(many=True), 401: AUTH_ERROR},
    )
    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def public(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(
            self.get_serializer(page, many=True).data
        )
