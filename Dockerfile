FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./backend/app
COPY --from=frontend-build /build/dist ./frontend/dist
RUN useradd --create-home twiggy
USER twiggy
WORKDIR /app/backend
ENV PYTHONUNBUFFERED=1 PORT=8000 FRONTEND_DIST=/app/frontend/dist SESSION_COOKIE_SECURE=true
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
