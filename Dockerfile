# Receita da imagem do programa: Python com leitor de folheto por
# inteligência artificial (RapidOCR, rede neural leve que roda no
# processador do servidor, sem placa de vídeo), leitor antigo de
# reserva (Tesseract em português), conversor de PDF em imagem e
# bibliotecas do banco e das fotos.
# Base "slim" (não Alpine) porque a rede neural usa bibliotecas
# prontas para esse sistema; continua leve para o servidor dele.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-por poppler-utils libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir psycopg2-binary Pillow numpy \
        rapidocr-onnxruntime

# Pasta de trabalho dentro do container.
WORKDIR /app
# Arquivos do programa, incluindo a carga histórica única e o conferidor de comentários.
COPY banco.py identidade_produto.py fontes_lojas.py varredura.py servidor.py criar_admin.py aplicar_imagens.py online.py versao.py versao-fase.txt instagram_ofertas.py carga_historica.py conferir_comentarios.py catalogo_lojas.json /app/

# Fuso de São Paulo e registro sem atraso, para o log sair na hora.
ENV TZ=America/Sao_Paulo PYTHONUNBUFFERED=1
# Portas internas: página do programa e ponte do Power BI.
EXPOSE 8899 5433
# Ao subir o container, inicia o servidor do programa.
CMD ["python3", "/app/servidor.py"]
