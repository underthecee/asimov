FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin asiimov \
    && mkdir -p /app /data \
    && chown -R asiimov:asiimov /app /data

WORKDIR /app

COPY asiimov ./asiimov
COPY scripts/web_play.py scripts/playtest_digest.py ./scripts/
COPY build/web-live ./build/web-live
COPY client/web/hill_vista.jpg ./client/web/hill_vista.jpg
COPY client/godot/art/person_*.png ./client/godot/art/
COPY deploy/fly/entrypoint.sh ./deploy/fly/entrypoint.sh

RUN chmod 0755 /app/deploy/fly/entrypoint.sh \
    && chown -R asiimov:asiimov /app

EXPOSE 8080

ENTRYPOINT ["/app/deploy/fly/entrypoint.sh"]
