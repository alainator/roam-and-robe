# One of the two apps (APP=roam or APP=robe). Only Python's standard library is needed. Built by compose.yaml, or from the repo's root:
#   docker build -f deploy/app.Dockerfile --build-arg APP=roam -t roam-app .
FROM python:3.13-alpine
ARG APP
RUN adduser -D -u 1000 app && mkdir /data && chown app:app /data && test -n "$APP"
COPY ${APP}/app /app
ENV APP=${APP} DB_PATH=/data/${APP}.db PORT=8080 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER app
WORKDIR /app
EXPOSE 8080
VOLUME /data
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
CMD ["python3", "/app/server.py"]
