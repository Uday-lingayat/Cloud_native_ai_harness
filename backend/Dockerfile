FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml .
COPY backend/app backend/app
RUN pip install --no-cache-dir -e .

# Export only the reviewed fixtures from HEAD. The build mount stays out of image layers.
RUN --mount=type=bind,source=.git,target=/source.git \
    mkdir -p /app/fixtures /data && \
    for name in buggy_calc date_ranges inventory_stream; do \
        git --git-dir=/source.git archive --format=zip -o "/app/fixtures/$name.zip" HEAD \
            "demo_repos/$name" "scripts/reference_fixes/$name.patch" || exit 1; \
    done
ENV CODEHARNESS_FIXTURE_ARCHIVES=/app/fixtures
COPY --from=frontend /build/dist /app/dashboard
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
