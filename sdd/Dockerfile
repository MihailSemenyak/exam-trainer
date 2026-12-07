FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/exam
COPY requirements.txt /srv/exam/requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY . /srv/exam/
RUN DJANGO_SECRET_KEY=only-for-static-build-never-used-at-runtime POSTGRES_PASSWORD=unused \
    python manage.py collectstatic --noinput \
    && useradd --uid 10001 --create-home exam
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--access-logfile=-", "--error-logfile=-"]
