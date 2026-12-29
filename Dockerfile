# Build the Vue bundle separately so the runtime image contains only production artifacts.
FROM node:22-alpine AS frontend-builder
WORKDIR /src/frontend
COPY frontend/package.json ./
COPY frontend/ ./
RUN npm install --no-audit --no-fund && npm run typecheck && npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 scenechoice
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY --from=frontend-builder /src/frontend/dist ./frontend/dist
RUN chown -R scenechoice:scenechoice /app
USER scenechoice
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
CMD ["sh", "-c", "python -m alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"]
