FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
# The two search models, 57 MB, become part of the image, so that it starts without the internet.
# They have a layer of their own that only changes with these files.
COPY app/__init__.py app/config.py app/db.py app/models.py app/retrieval_models.py ./app/
RUN python -m app.retrieval_models
COPY alembic.ini ./
COPY migrations ./migrations
COPY samples ./samples
COPY app ./app
RUN useradd --system app
USER app
EXPOSE 8400
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8400"]
