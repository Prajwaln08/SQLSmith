# SQLSmith public showcase for a Hugging Face Docker Space.
# Assembled into a Space repo by scripts/deploy_hf_space.py; not built from the repository root.
# SQLSMITH_ENV=demo locks the gateway to the mock backend, built-in synthetic tenants and
# per-process demo keys (see Settings.validate). PRODUCTION_NO_GO.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.12-slim
LABEL org.opencontainers.image.title="sqlsmith-space" \
      org.opencontainers.image.description="SQLSmith public demo (mock backend, synthetic data). PRODUCTION_NO_GO." \
      org.opencontainers.image.source="https://github.com/Prajwaln08/SQLSmith" \
      org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLSMITH_ENV=demo \
    SQLSMITH_BACKEND=mock \
    SQLSMITH_HOST=0.0.0.0 \
    SQLSMITH_PORT=8077 \
    SQLSMITH_ENABLE_PUBLIC_LISTENER=true \
    SQLSMITH_FIXTURE_DIR=/tmp/sqlsmith-fixtures
# Hugging Face runs Space containers as UID 1000.
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin sqlsmith
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels sqlsmith && rm -rf /wheels
USER 1000
EXPOSE 8077
CMD ["sqlsmith", "serve"]
