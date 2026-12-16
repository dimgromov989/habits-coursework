from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from config.schema import (
    ACCESS_TOKEN,
    AUTH_ERROR,
    TOKEN_PAIR,
    VALIDATION_ERROR,
)
from .serializers import ProfileSerializer, RegistrationSerializer


@extend_schema_view(
    post=extend_schema(
        summary="Регистрация",
        auth=[],
        responses={201: RegistrationSerializer, 400: VALIDATION_ERROR},
    )
)
class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()


@extend_schema_view(
    get=extend_schema(
        summary="Мой профиль",
        responses={200: ProfileSerializer, 401: AUTH_ERROR},
    ),
    put=extend_schema(
        summary="Изменить Telegram-чат",
        responses={
            200: ProfileSerializer,
            400: VALIDATION_ERROR,
            401: AUTH_ERROR,
        },
    ),
    patch=extend_schema(
        summary="Привязать или отвязать Telegram-чат",
        responses={
            200: ProfileSerializer,
            400: VALIDATION_ERROR,
            401: AUTH_ERROR,
        },
    ),
)
class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer

    def get_object(self):
        return self.request.user


@extend_schema_view(
    post=extend_schema(
        summary="Вход по username и password",
        responses={200: TOKEN_PAIR, 400: VALIDATION_ERROR, 401: AUTH_ERROR},
    )
)
class LoginView(TokenObtainPairView):
    pass


@extend_schema_view(
    post=extend_schema(
        summary="Обновление JWT access",
        responses={200: ACCESS_TOKEN, 400: VALIDATION_ERROR, 401: AUTH_ERROR},
    )
)
class RefreshView(TokenRefreshView):
    pass
