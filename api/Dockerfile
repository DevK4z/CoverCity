# Ngữ cảnh build là thư mục gốc: docker build -f api/Dockerfile -t covercity .
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY core/ core/
COPY api/ api/
RUN pip install --no-cache-dir ./core ./api
COPY data/ data/
COPY --from=web /web/dist web/
ENV COVERCITY_DATA=/app/data COVERCITY_WEB=/app/web
RUN useradd --no-create-home app
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn covercity_api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
