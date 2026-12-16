# Трекер полезных привычек

Бэкенд SPA по мотивам книги «Атомные привычки». Реализованы регистрация, JWT,
личные и публичные привычки, валидация, CORS и Telegram-напоминания через Celery.

## Установка и запуск

Нужны Python 3.13 и работающий Redis. Команды выполняются из корня проекта.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.template .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Для Linux активация окружения выполняется командой `source .venv/bin/activate`.
В `.env` задайте свой `DJANGO_SECRET_KEY`, адреса фронтенда в
`CORS_ALLOWED_ORIGINS` и подключения Redis. Файл читается через python-dotenv.
Переменные окружения процесса имеют приоритет. Секреты и локальные данные
исключены из Git.

Локально используется SQLite. Для PostgreSQL задайте `DATABASE_ENGINE=postgresql`
и значения `POSTGRES_*` из шаблона, затем примените миграции к выбранной базе.
Все экземпляры Django и worker должны использовать одну базу и одну таймзону.

Запустите отдельные процессы worker и Beat из того же каталога и окружения.

```powershell
python -m celery -A config worker --loglevel=info --pool=solo
python -m celery -A config beat --loglevel=info
```

Первая команда подходит для локального запуска в Windows. В Linux можно
использовать стандартный пул worker. Для одного расписания нужен один процесс Beat.
Приложение и Celery используют `DJANGO_TIME_ZONE`, по умолчанию Europe/Moscow.

## API

Swagger UI доступен по `/api/docs/`, ReDoc по `/api/redoc/`,
схема OpenAPI по `/api/schema/`, админка по `/admin/`.
В Swagger нажмите Authorize и введите access-токен.

| Метод и путь | Назначение |
| --- | --- |
| POST /api/users/register/ | Регистрация по username, email, password |
| POST /api/token/ | Получение access и refresh по username, password |
| POST /api/token/refresh/ | Получение нового access по refresh |
| GET /api/users/me/ | Собственный профиль |
| PUT, PATCH /api/users/me/ | Установка или очистка telegram_chat_id |
| GET /api/habits/ | Только свои привычки |
| GET /api/habits/public/ | Публичные привычки всех пользователей |
| POST /api/habits/ | Создание привычки |
| GET /api/habits/{id}/ | Чтение своей привычки |
| PUT, PATCH /api/habits/{id}/ | Изменение своей привычки |
| DELETE /api/habits/{id}/ | Удаление своей привычки |

Во все защищённые запросы передавайте `Authorization: Bearer <access>`.
Регистрация и публичный список доступны гостям. Чужая привычка по ID
возвращает 404, в том числе если она опубликована. Читать чужие опубликованные
привычки можно через публичный список. Этот список доступен только на чтение.

В списках используется LimitOffsetPagination с размером страницы 5.
Запрос `?limit=5&offset=5` получает следующую страницу.
Максимальный limit равен 5. Ответ содержит `count`, `next`, `previous`
и `results`. Профили, email и Telegram-чаты в публичный список не включаются.

Пример тела POST /api/habits/.

```json
{
  "place": "Парк у дома",
  "time": "19:00:00",
  "action": "Пройти вокруг квартала",
  "is_pleasant": false,
  "periodicity": 1,
  "reward": "Чашка чая",
  "duration": 120,
  "is_public": false
}
```

Владелец и `next_reminder_at` определяются сервером. Время задаётся в таймзоне
приложения. Периодичность допускает целые числа от 1 до 7 дней, по умолчанию 1.
Длительность задаётся в секундах от 1 до 120.

Вместо reward можно передать ID своей приятной привычки в related_habit.
Одновременно заполнить оба поля нельзя. У приятной привычки оба поля должны
быть пустыми. Полезную привычку можно сохранить без награды.
Нельзя связать привычку с самой собой или сделать связанное вознаграждение
неприятной привычкой. Перед удалением используемой приятной привычки удалите
связь. PATCH проверяет итоговые данные с учётом уже сохранённых полей.

Ошибки валидации возвращаются с кодом 400, отсутствие действительного JWT —
401, недоступная привычка — 404. Основные правила также закреплены
ограничениями базы данных. Запись собственных привычек сериализуется
блокировкой владельца в транзакции.

## Telegram и расписание

1. Создайте бота через [BotFather](https://t.me/BotFather) и внесите его токен
   в `TELEGRAM_BOT_TOKEN` файла `.env`.
2. Откройте личный чат с ботом и отправьте `/start`.
3. Получите ID своего личного чата из `message.chat.id` ответа метода
   [getUpdates](https://core.telegram.org/bots/api#getupdates) вашего бота.
   Запрос выполняется на `TELEGRAM_API_URL/bot<TOKEN>/getUpdates`.
4. Авторизуйтесь в приложении и выполните PATCH /api/users/me/ с телом
   `{"telegram_chat_id": 123456789}`. Один чат привязывается к одному профилю.
   Значение null отвязывает чат.
5. Создайте привычку на ближайшее время и оставьте Redis, worker и Beat запущенными.

Beat раз в минуту запускает `notifications.tasks.send_due_reminders`.
Задача выбирает просроченные напоминания активных пользователей с привязанным
чатом и отправляет действие, время, место, длительность и награду через
[sendMessage](https://core.telegram.org/bots/api#sendmessage).
Токен хранится только на сервере. Сообщения отправляются как обычный текст.

Первая дата выбирается на сегодня, если время ещё впереди, иначе на завтра.
После успешной отправки следующая дата сдвигается на periodicity календарных
дней от запланированной даты, с сохранением времени суток. После простоя
отправляется одно актуальное напоминание, затем выбирается будущая дата.
Изменение time или periodicity начинает расписание заново.

За один запуск обрабатывается до `REMINDER_BATCH_SIZE` привычек. При ошибке
Telegram срок не считается выполненным, повтор разрешается через
`REMINDER_RETRY_SECONDS` секунд, по умолчанию через 5 минут.
Блокировка строки привычки защищает от одновременной отправки несколькими
worker. Telegram не предоставляет ключ идемпотентности для sendMessage,
поэтому при потере ответа после доставки возможен повтор сообщения.

Тесты используют моки Telegram. Для проверки реальной доставки нужны ваш
бот, его токен и личный чат, в котором уже выполнен /start.

## Проверки

```powershell
python -m coverage run manage.py test
python -m coverage report > coverage.txt
python -m pycodestyle accounts habits notifications config manage.py
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn --file schema.yaml
```

Отчёт покрытия сохранён в coverage.txt. Порог покрытия задан в .coveragerc
и составляет 80%. Проверяются CRUD, доступы, публичный список, лимиты,
все правила привычек и PATCH, JWT, профиль, CORS, схема, расписание,
повторы напоминаний и ошибки Telegram.
