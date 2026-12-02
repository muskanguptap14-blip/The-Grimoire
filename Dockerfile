FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

COPY samples ./samples
COPY wheelhouse ./wheelhouse

RUN useradd --create-home grimoire
USER grimoire

EXPOSE 8765

CMD ["grimoire", "serve", "--host", "0.0.0.0", "--mode", "hosted", "--port", "8765", "--samples-dir", "/app/samples", "--wheelhouse", "/app/wheelhouse"]
