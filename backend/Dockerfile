FROM python:3.13-slim
ARG INSTALL_AI=0
WORKDIR /srv
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$INSTALL_AI" = "1" ]; then apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir -r requirements-ai.txt; fi
COPY . .
RUN useradd --create-home app && mkdir -p /data/uploads && chown app /data/uploads
USER app
EXPOSE 8000
# The API is reachable only through the nginx container, so its forwarded client address can be trusted.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
