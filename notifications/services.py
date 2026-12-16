import requests
from django.conf import settings


class TelegramError(Exception):
    pass


def send_reminder(chat_id, text):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise TelegramError("Токен Telegram не настроен.")
    try:
        response = requests.post(
            f"{settings.TELEGRAM_API_URL}/"
            f"bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=settings.TELEGRAM_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or not data.get("ok"):
            raise TelegramError("Telegram отклонил сообщение.")
        return data["result"]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        raise TelegramError(
            "Не удалось отправить Telegram-напоминание."
        ) from None
