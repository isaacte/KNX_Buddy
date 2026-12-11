FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    DJANGO_MEDIA_ROOT=/data/media

WORKDIR /app

RUN useradd --create-home --uid 1000 knx && mkdir -p /data/media && chown -R knx /data

# Dependencias (capa cacheable): `pip install .` solo instala lo declarado en pyproject.toml.
COPY pyproject.toml ./
RUN pip install .

COPY . .

# Tailwind con el binario standalone (sin Node) + estáticos para WhiteNoise.
RUN DJANGO_SECRET_KEY=build-only python manage.py tailwind build \
    && DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput \
    && rm -rf .django_tailwind_cli \
    && chmod +x docker/entrypoint.sh

USER knx
EXPOSE 8000
VOLUME ["/data"]
ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
