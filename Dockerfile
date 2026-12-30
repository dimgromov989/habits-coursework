FROM python:3.13-slim AS app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --create-home habits \
    && mkdir staticfiles \
    && chown habits:habits staticfiles

COPY manage.py .
COPY config/ config/
COPY accounts/ accounts/
COPY habits/ habits/
COPY notifications/ notifications/
USER habits

FROM app AS test
USER root
COPY requirements-dev.txt .coveragerc ./
RUN pip install --no-cache-dir -r requirements-dev.txt
ENV COVERAGE_FILE=/tmp/.coverage
USER habits

FROM app AS production
CMD ["sh", "-ec", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -"]
