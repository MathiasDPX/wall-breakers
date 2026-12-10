FROM python:3.11-slim

ARG GITHUB_SHA=development

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus-multiproc \
    GITHUB_SHA=${GITHUB_SHA}

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir gunicorn
RUN pip install --no-cache-dir -r requirements.txt
# libatomic1 is needed by Playwright's bundled Node driver to start at all;
# `--with-deps` then pulls in the rest of Chromium's system libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && playwright install --with-deps chromium

COPY . .

EXPOSE 8000

CMD ["gunicorn", "--config", "gunicorn.conf.py", "main:app"]
