# Backend image.
# Build context is the repository ROOT so that the knowledge base in documents/ is included.
# Local:   docker compose up --build
# Railway: Root Directory "/" (empty), Dockerfile Path "backend/Dockerfile".

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STUDENT_DB_PATH=/app/data/students.sqlite3 \
    STUDENT_UPLOAD_DIR=/app/data/uploads/profile_pictures \
    DOCUMENTS_DIR=/app/documents

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

RUN groupadd --system --gid 10001 appuser \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin appuser

COPY backend/*.py ./
COPY backend/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh \
 && chmod 755 /usr/local/bin/docker-entrypoint.sh

COPY documents ./documents
RUN mkdir -p /app/data/uploads/profile_pictures \
 && chown -R 10001:10001 /app/data /app/documents

EXPOSE 8000

# The platform sets PORT (Railway does this automatically). Defaults to 8000 locally.
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
