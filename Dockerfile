FROM python:3.12-alpine

RUN apk add --no-cache tesseract-ocr tesseract-ocr-data-por poppler-utils \
        jpeg-dev zlib-dev \
    && pip install --no-cache-dir psycopg2-binary Pillow numpy

WORKDIR /app
COPY banco.py varredura.py servidor.py criar_admin.py aplicar_imagens.py online.py catalogo_lojas.json /app/

ENV TZ=America/Sao_Paulo PYTHONUNBUFFERED=1
EXPOSE 8899 5433
CMD ["python3", "/app/servidor.py"]
