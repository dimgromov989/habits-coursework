from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.routers import DefaultRouter

from accounts.views import LoginView, ProfileView, RefreshView, RegisterView
from habits.views import HabitViewSet

router = DefaultRouter()
router.register("habits", HabitViewSet)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/users/register/", RegisterView.as_view(), name="register"),
    path("api/users/me/", ProfileView.as_view(), name="profile"),
    path("api/token/", LoginView.as_view(), name="token"),
    path("api/token/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
    path("api/", include(router.urls)),
]
