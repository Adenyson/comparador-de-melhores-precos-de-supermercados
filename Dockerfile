# Receita da imagem do programa: Python com leitor de texto do folheto
# (OCR em português), conversor de PDF em imagem e bibliotecas do banco
# e das fotos. O programa em si entra na cópia dos arquivos abaixo.
FROM python:3.12-alpine

RUN apk add --no-cache tesseract-ocr tesseract-ocr-data-por poppler-utils \
        jpeg-dev zlib-dev \
    && pip install --no-cache-dir psycopg2-binary Pillow numpy

# Pasta de trabalho dentro do container.
WORKDIR /app
COPY banco.py varredura.py servidor.py criar_admin.py aplicar_imagens.py online.py catalogo_lojas.json /app/

# Fuso de São Paulo e registro sem atraso, para o log sair na hora.
ENV TZ=America/Sao_Paulo PYTHONUNBUFFERED=1
# Portas internas: página do programa e ponte do Power BI.
EXPOSE 8899 5433
# Ao subir o container, inicia o servidor do programa.
CMD ["python3", "/app/servidor.py"]
