FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    NOVA_HOST=0.0.0.0 \
    NOVA_PORT=8000 \
    NOVA_DATA_DIR=/data

# Der Code nutzt relative Imports als Paket "nova.src"
WORKDIR /app
COPY requirements.txt nova/requirements.txt
RUN pip install --no-cache-dir -r nova/requirements.txt

COPY __init__.py nova/__init__.py
COPY src nova/src

RUN useradd -r -u 1000 nova && mkdir /data && chown nova /data
USER nova
VOLUME /data
EXPOSE 8000

CMD ["python", "-m", "nova.src.server"]
