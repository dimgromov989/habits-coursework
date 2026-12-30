# Трекер полезных привычек

Бэкенд SPA по мотивам книги «Атомные привычки». Реализованы регистрация, JWT,
личные и публичные привычки, валидация, CORS и Telegram-напоминания через Celery.

## Запуск одной командой

В корне проекта выполните команду с установленным Docker Desktop или
Docker Engine с современным плагином Compose (`docker compose` с поддержкой `--wait`).

```bash
docker compose up -d --build --wait
```

Откройте [Swagger UI](http://127.0.0.1:8080/api/docs/) или
[публичный список привычек](http://127.0.0.1:8080/api/habits/public/).
При первом запуске база пуста. Устанавливать Python на хост и создавать
`.env` для локального запуска не требуется.

| Контейнер | Назначение |
| --- | --- |
| db | PostgreSQL 16 хранит пользователей и привычки |
| redis | Брокер Celery и хранилище результатов |
| web | Django под Gunicorn, при старте применяет миграции и собирает статику |
| worker | Выполняет фоновые задачи после готовности web |
| beat | Раз в минуту ставит в очередь проверку напоминаний |
| nginx | Принимает HTTP-запросы, раздаёт статику и проксирует запросы к web |

Наружу опубликован только Nginx, локально на `127.0.0.1:8080`.
База, Redis и статика используют именованные тома. Для смены порта
добавьте `HTTP_PORT=8081` в `.env` и повторите команду запуска.
Для Telegram добавьте в тот же файл `TELEGRAM_BOT_TOKEN`.
В Compose база и адреса Redis заданы через имена сервисов. Значения
пароля БД и ключа Django по умолчанию предназначены только для локальной разработки.
При изменении `DJANGO_ALLOWED_HOSTS` оставьте `127.0.0.1` для проверок готовности.

```bash
docker compose ps
docker compose logs --tail=50 web worker beat nginx
docker compose exec web python manage.py createsuperuser
docker compose down
```

Последняя команда останавливает проект, сохраняя данные. Для запуска тех же
проверок, что в CI, из Bash или Git Bash выполните `bash deploy/check.sh`.
Скрипт запускает PostgreSQL и Redis, собирает тестовый образ и создаёт
отдельную тестовую базу. Остановить оставшиеся сервисы можно через `docker compose down`.

## GitHub Actions и деплой

[Workflow](.github/workflows/ci-cd.yml) запускается для PR в `develop`
и для каждого push в `develop`, включая слияние PR.

1. `verify` проверяет синтаксис скрипта деплоя, конфигурацию Compose,
   стиль Python, настройки Django, миграции и OpenAPI. Тесты работают
   с PostgreSQL, порог покрытия составляет 80%.
2. `build` собирает образ с тегом SHA коммита, запускает все шесть сервисов
   и проверяет публичный API, статику и выполнение задачи Celery через Redis.
3. Только при успешном push-пайплайне в `develop` [скрипт деплоя](deploy/deploy.sh)
   передаёт этот же образ по SSH через `docker save` и `docker load`,
   копирует Compose и конфигурацию Nginx в `~/habits` на ВМ. Затем запускает
   Compose без пересборки, ждёт готовности контейнеров, проверяет статику
   и запрашивает публичный API с GitHub Runner. В PR шаг деплоя пропускается.

### Подготовка ВМ в Yandex Cloud

1. Создайте выделенную ВМ Ubuntu 24.04 x86-64 с публичным IPv4 и доступом
   по SSH. Разрешите входящие TCP 22 для деплоя и TCP 80 для HTTP.
   Хосту нужен исходящий доступ к Docker Hub. Для проверки используйте
   тестовые данные. Перед работой с реальными паролями и JWT настройте HTTPS.
2. Установите [Docker Engine и Compose plugin](https://docs.docker.com/engine/install/ubuntu/)
   из репозитория Docker. На ВМ выполните команды ниже для отдельного пользователя.

```bash
sudo systemctl enable --now docker
sudo adduser --disabled-password --gecos "" deploy
sudo usermod -aG docker deploy
sudo install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
sudo -u deploy docker info
sudo -u deploy docker compose version
```

3. Создайте отдельную пару ключей для Actions на доверенном компьютере
   в Bash без парольной фразы. Замените `VM_IP` и `ubuntu` на адрес и
   имя администратора вашей ВМ. До подключения сверьте отпечаток ключа хоста
   с выводом `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` в консоли ВМ.

```bash
ssh-keygen -t ed25519 -N '' -f ~/.ssh/habits_actions
cat ~/.ssh/habits_actions.pub | ssh ubuntu@VM_IP 'sudo -u deploy tee -a /home/deploy/.ssh/authorized_keys >/dev/null && sudo chmod 600 /home/deploy/.ssh/authorized_keys'
ssh -i ~/.ssh/habits_actions deploy@VM_IP 'docker compose version && openssl version'
ssh ubuntu@VM_IP 'cat /etc/ssh/ssh_host_ed25519_key.pub'
```

Доступ к [группе docker](https://docs.docker.com/engine/install/linux-postinstall/)
даёт права уровня root. Защитите ветку `develop`, ограничьте доступ к ключу.

### Секреты и первый запуск

В GitHub откройте **Settings → Secrets and variables → Actions → New repository secret**.
До слияния в `develop` добавьте четыре секрета.

| Секрет | Значение |
| --- | --- |
| `DEPLOY_HOST` | Публичный IPv4 или DNS-имя ВМ без схемы и порта |
| `DEPLOY_USER` | `deploy` |
| `DEPLOY_SSH_KEY` | Содержимое приватного файла `~/.ssh/habits_actions` целиком с переносами строк |
| `DEPLOY_KNOWN_HOSTS` | Одна строка из адреса `DEPLOY_HOST`, пробела и проверенного публичного ключа хоста, например `VM_IP ssh-ed25519 AAAA…` |

При первом деплое скрипт создаёт на сервере `~/habits/.env` с закрытыми
правами, случайным ключом Django, паролем PostgreSQL, `DJANGO_DEBUG=0`
и портом 80. Следующие деплои сохраняют эти секреты и обновляют `APP_TAG`.
При необходимости добавьте токен Telegram в этот файл и выполните
`cd ~/habits && docker compose up -d --no-build --wait`.
При смене IP обновите секреты адреса и ключа хоста, а также `DJANGO_ALLOWED_HOSTS` на ВМ.

Проверьте журнал во вкладке **Actions** и откройте `http://VM_IP/api/docs/`.
Для диагностики на ВМ выполните `cd ~/habits && docker compose ps` и
`docker compose logs --tail=80`. После исправления настроек повторите
неудачный запуск через **Re-run jobs**. После проверки остановите ВМ в
консоли Yandex Cloud и проверьте расходы на оставшиеся ресурсы.

## Запуск без Docker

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

При запуске без Docker по умолчанию используется SQLite. Для PostgreSQL задайте `DATABASE_ENGINE=postgresql`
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
