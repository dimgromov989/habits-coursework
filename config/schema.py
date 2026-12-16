from drf_spectacular.utils import OpenApiResponse, inline_serializer
from rest_framework import serializers

DETAIL = inline_serializer(
    "ErrorDetail", fields={"detail": serializers.CharField()}
)
AUTH_ERROR = OpenApiResponse(DETAIL, description="Нужен действительный JWT.")
NOT_FOUND = OpenApiResponse(
    DETAIL, description="Привычка не найдена или недоступна."
)
VALIDATION_ERROR = OpenApiResponse(
    response={
        "oneOf": [
            {
                "type": "object",
                "additionalProperties": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "string"}},
                    ]
                },
            },
            {"type": "array", "items": {"type": "string"}},
        ]
    },
    description="Ошибки полей или правил привычки.",
)
TOKEN_PAIR = inline_serializer(
    "TokenPair",
    fields={
        "access": serializers.CharField(),
        "refresh": serializers.CharField(),
    },
)
ACCESS_TOKEN = inline_serializer(
    "AccessToken", fields={"access": serializers.CharField()}
)
