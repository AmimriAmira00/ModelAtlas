FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --disable-pip-version-check --no-cache-dir --timeout 60 -r requirements.txt && useradd -u 10001 -M atlas
COPY app app
COPY alembic alembic
COPY alembic.ini .
USER atlas
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--no-access-log","--forwarded-allow-ips=*"]
