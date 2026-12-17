# MODGUARD: one container serves the website and the API from the same HTTPS address.
# Build:  docker build -t modguard .      Run:  docker run -p 8000:8000 --env-file backend/.env modguard

# ---- 1. build the React website
FROM node:22-alpine AS web
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- 2. Python API + the built website
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /app/frontend/dist /app/frontend/dist
RUN useradd --create-home modguard && chown -R modguard /app
USER modguard
EXPOSE 8000
# Hosts such as Render and Railway set $PORT; --proxy-headers keeps HTTPS redirect URLs correct behind their proxy
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
