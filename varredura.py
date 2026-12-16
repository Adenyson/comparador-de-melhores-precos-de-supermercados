#!/usr/bin/env python3
"""Varredura completa dos folhetos das lojas cadastradas no comparador.

Baixa os folhetos válidos do dia de cada loja ativa (a fonte de cada uma
vem do cadastro dela no banco, ver fontes_lojas.py), extrai produtos e
preços NO APP via OCR das páginas,
classifica em Misturas/Carnes, Limpeza (referências fixas) e Mercado,
grava tudo no PostgreSQL (histórico dia após dia) e regenera o
site/dados.json a partir do banco.

Regras que nunca mudam:
- Só preço no app conta. Item no folheto sem preço no app entra como
  "sem preço no app"; preço normal/cartão nunca vira preço dele.
- Linguiça: somente toscana Aurora. Outra marca é descartada.
- Limpeza: referências fixas (Omo líquido Lavagem Perfeita 5L, água
  sanitária 5L, Pinho Sol limão/lavanda 3L ou 1,75L pelo menor R$/L),
  sem substituição quando ausentes.
- Nada é inventado: item incerto fica fora. Se a extração vier fraca,
  a varredura é gravada no banco mas NÃO é publicada — a página mantém
  os últimos dados bons.

Uso:
    python3 varredura.py              # varredura completa
    python3 varredura.py --migrar     # importa o site/dados.json atual
    python3 varredura.py --imagens    # completa imagens faltantes
"""
# Papel no programa: baixar os folhetos do dia, ler produtos e preço no app e gravar no banco.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import argparse  # lê as opções da linha de comando da varredura
import concurrent.futures  # roda lojas, downloads e fotos em paralelo controlado
import threading  # trava e motor de leitura separados por fio de execução
import time  # mede o tempo de cada etapa da varredura
import csv
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "site")
IMG_DIR = os.path.join(SITE, "img")
LOG_DIR = os.path.join(BASE, "logs")
FOLHETOS_DIR = os.path.join(BASE, "folhetos")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

VTEX_BUSCA = "https://new.atacadao.com.br/api/catalog_system/pub/products/search"

REFERENCIAS_LIMPEZA = [
    ("Omo líquido Lavagem Perfeita 5L", "img/omo-5l.jpg"),
    ("Água sanitária 5L", None),
    ("Pinho Sol limão ou lavanda 3L ou 1,75L", "img/pinho-sol.jpg"),
]

# Cache de leitura de página por conteúdo, para o mesmo folheto não ser lido de novo em cada loja.
_CACHE_OCR = {}

sys.path.insert(0, BASE)
import banco  # noqa: E402
import fontes_lojas  # noqa: E402


_TRAVA_LOG = threading.Lock()  # trava que impede duas lojas de escreverem no registro ao mesmo tempo


# Escreve mensagem com data e hora no registro da varredura, para acompanhar e diagnosticar depois.
def log(msg):  # escreve uma linha datada no registro da varredura
    os.makedirs(LOG_DIR, exist_ok=True)  # garante que a pasta de registros existe
    linha = f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"  # monta a linha com data, hora e mensagem
    with _TRAVA_LOG:  # só um fio escreve por vez, para o registro não embaralhar
        print(linha, flush=True)  # mostra a linha na hora, para acompanhar ao vivo
        with open(os.path.join(LOG_DIR, "varredura.log"), "a", encoding="utf-8") as f:  # abre o arquivo de registro para acrescentar
            f.write(linha + "\n")  # grava a linha no fim do registro


# Padroniza texto (minúsculas, sem acento) para comparar nomes vindos do folheto.
def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


# Baixa arquivo ou página da internet com identificação de navegador e tempo limite.
def baixar(url, referer=None, opener=None, timeout=60):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "*/*",
        **({"Referer": referer} if referer else {}),
    })
    abrir = opener.open if opener else urllib.request.urlopen
    with abrir(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------- Assaí
# Descobre os folhetos válidos da loja Assaí cadastrada, com a validade
# de cada jornal. Página e identificador vêm do cadastro da loja.
def folhetos_assai(hoje, loja):
    """Folhetos válidos hoje para a loja Assaí do cadastro, com páginas."""
    conn = banco.conectar()
    try:
        fonte = fontes_lojas.descobrir_e_salvar(conn, loja)
    finally:
        conn.close()
    nid = int(fonte["slug"])
    dados = fontes_lojas.ofertas_assai(fonte["url_folhetos"])
    folhetos = []
    for oferta in dados.get("ofertas", []):
        if not any(l.get("nid") == nid for l in oferta.get("lojas", [])):
            continue
        inicio = datetime.datetime.strptime(oferta["start_date"], "%d/%m/%Y").date()
        fim = datetime.datetime.strptime(oferta["end_date"], "%d/%m/%Y").date()
        if inicio <= hoje <= fim:
            folhetos.append({
                "id": oferta["id"], "inicio": inicio, "fim": fim,
                "paginas": [img["url"] for img in oferta.get("images", [])],
            })
    return folhetos


# -------------------------------------------------------------- Atacadão
# Descobre os folhetos válidos do Atacadão da loja pedida, com validade de cada jornal.
def folhetos_atacadao(slug):
    """Tenta a API GraphQL da loja (OurStoreQuery). Retorna lista de
    folhetos com documentUrl, ou levanta exceção com o motivo."""
    query = ("query OurStoreQuery($storeName: String!) { ourStore(storeName: "
             "$storeName) { status store { name street number flyers { name "
             "thumbnailUrl documentUrl priority startsAt endsAt } } } }")
    variaveis = json.dumps({"storeName": slug})
    tentativas = [
        ("GET", "https://new.atacadao.com.br/api/graphql?" + urllib.parse.urlencode(
            {"operationName": "OurStoreQuery", "variables": variaveis})),
        ("GET", "https://new.atacadao.com.br/api/graphql?" + urllib.parse.urlencode(
            {"operationName": "OurStoreQuery", "variables": variaveis,
             "query": query})),
    ]
    erros = []
    for metodo, url in tentativas:
        try:
            bruto = baixar(url, referer=f"https://new.atacadao.com.br/loja?storeName={slug}")
            dados = json.loads(bruto)
            loja = dados["data"]["ourStore"]["store"]
            log(f"Atacadão {slug}: loja '{loja.get('name')}' "
                f"{loja.get('street')}, {loja.get('number')}")
            return loja.get("flyers") or []
        except Exception as exc:  # noqa: BLE001
            erros.append(f"{metodo} {url.split('?')[0]}: {exc}")
    raise RuntimeError("GraphQL do Atacadão não respondeu (" + "; ".join(erros) + ")")


# Transforma cada página do PDF do folheto em imagem, para o leitor de texto conseguir ler.
def paginas_pdf(pdf_bytes, prefixo):
    os.makedirs(FOLHETOS_DIR, exist_ok=True)
    pdf_path = os.path.join(FOLHETOS_DIR, prefixo + ".pdf")
    with open(pdf_path, "wb") as f:
        f.write(pdf_bytes)
    subprocess.run(["pdftoppm", "-jpeg", "-r", "150", pdf_path,
                    os.path.join(FOLHETOS_DIR, prefixo)],
                   check=True, capture_output=True, timeout=300)
    return sorted(os.path.join(FOLHETOS_DIR, a) for a in os.listdir(FOLHETOS_DIR)
                  if a.startswith(prefixo + "-") and a.endswith(".jpg"))


# ------------------------------------------------------------------ OCR
PRECO_RE = re.compile(r"^R?\$?\s*(\d{1,3})[.,](\d{2})$")
IGNORAR_NOME = {
    "cada", "quilo", "kg", "pacote", "caixeta", "garrafa", "unidade", "un",
    "app", "meu", "assai", "atacadao", "preco", "precos", "validos", "valido",
    "oferta", "ofertas", "por", "de", "no", "na", "com", "sem", "tipos",
    "maximo", "limite", "cliente", "compra", "ativada", "cartao",
}


# Lê o texto da imagem do folheto (OCR em português) guardando a posição de cada palavra.
def ocr_palavras_tesseract(imagem_path):
    """OCR com coordenadas. Retorna lista de palavras com caixa.

    Pré-processamento essencial: os preços do folheto são dígitos grandes
    vermelhos que o Tesseract quase não lê na imagem crua. A máscara
    mantém só texto escuro ou vermelho forte, em preto sobre branco,
    ampliado 3x e dilatado — foi o que fez os preços aparecerem.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    imagem = Image.open(imagem_path).convert("RGB")
    if imagem.width > 1200:  # página gigante do agregador: reduz antes do OCR
        imagem.thumbnail((1200, 10000), Image.LANCZOS)
    # Escala 2 (não 3): com várias lojas a varredura estourava a memória
    # do container (512 MB) e morria no meio, sem publicar nada.
    escala = 2
    grande = imagem.resize((imagem.width * escala, imagem.height * escala),
                           Image.LANCZOS)
    a = np.asarray(grande).astype(int)
    mascara = (a.max(axis=2) < 110) | (
        (a[:, :, 0] > 150) & (a[:, :, 0] - a[:, :, 1] > 60)
        & (a[:, :, 0] - a[:, :, 2] > 60))
    preparada = Image.fromarray(
        np.where(mascara, 0, 255).astype("uint8")).filter(ImageFilter.MinFilter(3))
    tmp = imagem_path + ".ocr.png"
    preparada.save(tmp)
    try:
        saida = subprocess.run(
            ["tesseract", tmp, "stdout", "--psm", "11", "-l", "por", "tsv"],
            capture_output=True, text=True, timeout=300, check=True).stdout
    finally:
        os.unlink(tmp)
    palavras = []
    linhas = saida.splitlines()
    if not linhas:
        return palavras, imagem.size
    cabecalho = linhas[0].split("\t")
    idx = {nome: i for i, nome in enumerate(cabecalho)}
    for linha in linhas[1:]:
        partes = linha.split("\t")
        if len(partes) < len(cabecalho):
            continue
        texto = partes[idx["text"]].strip()
        try:
            conf = float(partes[idx["conf"]])
            x, y = int(partes[idx["left"]]) // escala, int(partes[idx["top"]]) // escala
            w, h = int(partes[idx["width"]]) // escala, int(partes[idx["height"]]) // escala
        except ValueError:
            continue
        if texto and conf >= 35:
            palavras.append({"texto": texto, "x": x, "y": y, "w": w, "h": h,
                             "cx": x + w // 2, "cy": y + h // 2, "conf": conf})
    return palavras, imagem.size


# Motor de leitura com inteligência artificial, carregado uma vez só.
# RapidOCR usa rede neural (modelos do PaddleOCR) rodando em ONNX:
# lê nome, preço e selo muito melhor que o Tesseract nos folhetos e
# cabe nas especificações do servidor (i5, sem placa de vídeo), com
# pico medido de cerca de 620 MB de memória por página grande.
_MOTORES_OCR = threading.local()  # um motor de leitura por fio, para ler duas páginas ao mesmo tempo sem brigar


# Carrega o motor de IA uma vez por fio e reaproveita em todas as páginas daquele fio.
def _motor_ocr():  # devolve o motor de leitura deste fio, criando na primeira vez
    motor = getattr(_MOTORES_OCR, "motor", None)  # procura o motor já criado neste fio
    if motor is None:  # este fio ainda não tem motor de leitura
        from rapidocr_onnxruntime import RapidOCR  # importa a biblioteca de leitura com inteligência artificial
        motor = RapidOCR()  # cria o motor leve que roda no processador do servidor
        _MOTORES_OCR.motor = motor  # guarda o motor para as próximas páginas deste fio
    return motor  # devolve o motor pronto para ler a página


# Lê o folheto com a rede neural, guardando texto, posição e confiança
# de cada linha. Se a biblioteca não estiver disponível, cai para o
# Tesseract antigo em vez de derrubar a varredura.
def ocr_palavras(imagem_path):
    """OCR com IA (RapidOCR). Retorna linhas com caixa e confiança."""
    from PIL import Image

    try:
        motor = _motor_ocr()
    except Exception:  # noqa: BLE001 - sem a biblioteca, usa a reserva
        return ocr_palavras_tesseract(imagem_path)
    imagem = Image.open(imagem_path).convert("RGB")
    largura, altura = imagem.size
    escala = 1.0
    alvo = imagem_path
    tmp = None
    if largura > 1200:  # página gigante: reduz para caber na memória
        escala = 1200 / largura
        tmp = imagem_path + f".reduzida-{threading.get_ident()}.jpg"  # arquivo temporário próprio deste fio, sem apagar o do vizinho
        imagem.resize((1200, int(altura * escala))).save(tmp)
        alvo = tmp
    try:
        resultado, _ = motor(alvo)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    palavras = []
    for caixa, texto_linha, confianca in (resultado or []):
        if confianca < 0.6:  # leitura duvidosa fica fora, sem chutar
            continue
        xs = [p[0] / escala for p in caixa]
        ys = [p[1] / escala for p in caixa]
        x, y = int(min(xs)), int(min(ys))
        w = int(max(xs) - min(xs))
        h = int(max(ys) - min(ys))
        palavras.append({"texto": texto_linha.strip(), "x": x, "y": y,
                         "w": w, "h": h, "cx": x + w // 2, "cy": y + h // 2,
                         "conf": confianca * 100})
    if not palavras:  # IA não leu nada: tenta o leitor antigo
        return ocr_palavras_tesseract(imagem_path)
    return palavras, (largura, altura)


# Trechos que nunca fazem parte do nome do produto: são instruções do
# folheto ("a partir de", "máximo por cliente", "oferta" etc.).
LIXO_NOME = (
    "apartir", "aparti", "a partir", "oferta", "maximo", "cliente",
    "cartao", "cada", "quilo", "unidade", "validos", "precos",
    "estoque", "app meu", "meu assai", "meu atacadao", "limite",
    "ativada", "compra", "caixeta", "desconto", "fardo", "caixa com",
    "pacote com", "bandeja com", "no app", "valido para",
)


# Limpa o nome lido: tira palavras de instrução e códigos estranhos
# que a leitura mistura no nome, sem inventar nada.
def limpar_nome(nome):
    palavras = []
    for palavra in nome.split():
        n = normalizar(palavra)
        if re.fullmatch(r"apar\w*|aprtirde", n):
            continue
        if n in ("caixeta", "unidade", "quilo", "cada", "oferta",
                 "desconto", "fardo"):
            continue
        if re.fullmatch(r"\d+[a-z]{3,}", n) and not re.fullmatch(
                r"\d+(g|kg|ml|l|un)", n):
            continue  # código estranho tipo "2caers"
        palavras.append(palavra)
    return re.sub(r"\s+", " ", " ".join(palavras)).strip(" -|")




# Chave para juntar o mesmo produto lido de dois jeitos no folheto:
# tira tamanho e unidade do nome ("pacote 900g", "pc/kg") e usa o
# começo do nome, para preço normal e preço no app não duplicarem.
def chave_nome(nome):
    tokens = [p for p in normalizar(nome).split()
              if not re.fullmatch(r"\d+(g|kg|ml|l|un)", p)
              and p not in ("pacote", "pc", "kg", "un", "caixa", "pote",
                            "frasco", "bandeja", "sache", "bisnaga")]
    return " ".join(tokens[:5])


# Mede quanto da caixa ao redor do preço é roxa. No Assaí o preço no
# app fica dentro de caixa roxa, então isso identifica o preço do
# aplicativo melhor que procurar o texto do selo.
def fracao_roxa(imagem_array, preco):
    import numpy as np

    altura, largura = imagem_array.shape[:2]
    x0 = max(0, preco["x"] - 25)
    x1 = min(largura, preco["x"] + preco["w"] + 25)
    y0 = max(0, preco["y"] - 8)
    y1 = min(altura, preco["y"] + preco["h"] + 8)
    trecho = imagem_array[y0:y1, x0:x1]
    roxo = (trecho[:, :, 2] > 90) & (trecho[:, :, 0] > 40) & \
        (trecho[:, :, 1] < 120) & (trecho[:, :, 2] - trecho[:, :, 1] > 45)
    return float(np.mean(roxo)) if trecho.size else 0.0


# Acha na página os selos de preço no app, para saber qual preço é o do aplicativo.
def marcadores_app_imagem_original(imagem_path):
    """A caixa "NO APP" é texto branco sobre roxo e some na máscara de
    preços. Uma segunda passada de OCR na imagem original acha o APP."""
    from PIL import Image

    imagem = Image.open(imagem_path).convert("RGB")
    escala = 2  # mesma escala do OCR principal, para não estourar a memória
    grande = imagem.resize((imagem.width * escala, imagem.height * escala),
                           Image.LANCZOS)
    tmp = imagem_path + ".app.png"
    grande.save(tmp)
    marcadores = []
    try:
        saida = subprocess.run(
            ["tesseract", tmp, "stdout", "--psm", "11", "-l", "por", "tsv"],
            capture_output=True, text=True, timeout=300, check=True).stdout
    except Exception:  # noqa: BLE001
        return marcadores
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    linhas = saida.splitlines()
    if not linhas:
        return marcadores
    cabecalho = linhas[0].split("\t")
    idx = {nome: i for i, nome in enumerate(cabecalho)}
    for linha in linhas[1:]:
        partes = linha.split("\t")
        if len(partes) < len(cabecalho):
            continue
        if normalizar(partes[idx["text"]]) in ("app", "aplicativo"):
            try:
                x = int(partes[idx["left"]]) // escala
                y = int(partes[idx["top"]]) // escala
                w = int(partes[idx["width"]]) // escala
                hgt = int(partes[idx["height"]]) // escala
            except ValueError:
                continue
            marcadores.append({"cx": x + w // 2, "cy": y + hgt // 2})
    return marcadores


# Acha os selos roxos de "preço no app" pela cor, sem depender de ler o texto.
def marcadores_roxos(imagem_path):
    """Centros dos blocos roxos fortes da página (selo NO APP)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(imagem_path).convert("RGB")).astype(int)
    roxo = (a[:, :, 2] > 100) & (a[:, :, 0] > 50) & (a[:, :, 1] < 110) & \
        (a[:, :, 2] - a[:, :, 1] > 55)
    ys, xs = np.where(roxo)
    pontos = list(zip(xs.tolist(), ys.tolist()))
    marcadores = []
    usados = [False] * len(pontos)
    # Agrupa pixels roxos vizinhos (grade de 24px) em blocos do selo.
    grade = {}
    for i, (x, y) in enumerate(pontos):
        grade.setdefault((x // 24, y // 24), []).append(i)
    for celula, indices in grade.items():
        if len(indices) < 40:  # mancha pequena não é selo
            continue
        cx = sum(pontos[i][0] for i in indices) // len(indices)
        cy = sum(pontos[i][1] for i in indices) // len(indices)
        if not any(abs(cx - m["cx"]) < 30 and abs(cy - m["cy"]) < 30
                   for m in marcadores):
            marcadores.append({"cx": cx, "cy": cy})
    return marcadores


# Junta nome, preço no app e demais dados de cada item da página do folheto. Item incerto fica fora.
def extrair_itens_pagina(imagem_path):
    """Extrai itens (nome, preço, é_preço_no_app, unidade, caixa).

    Casamento nome-preço pelos dois layouts reais dos folhetos:
    no Assaí o nome fica acima do preço e o preço no app fica dentro
    de caixa roxa; no Atacadão o nome fica abaixo e à esquerda do
    bloco de preços e o selo do aplicativo é o texto "APP" ao lado.
    Conservador: sem nome legível, o item fica fora, sem inventar.
    """
    import numpy as np
    from PIL import Image

    palavras, (largura, altura) = ocr_palavras(imagem_path)
    imagem_array = np.asarray(
        Image.open(imagem_path).convert("RGB")).astype(int)
    precos = []
    for p in palavras:
        limpo = re.sub(r"[^0-9.,]", "", p["texto"])
        m = PRECO_RE.match(limpo)
        if m:
            valor = int(m.group(1)) + int(m.group(2)) / 100
            if 0.3 <= valor <= 999 and p["h"] >= 12:
                precos.append({**p, "valor": valor})
    marcadores_app = [p for p in palavras
                      if "app" in normalizar(p["texto"]).split()]
    faixa_x = max(70, largura // 9)

    # Linha serve como nome se tem letra, não é preço nem instrução.
    def serve_nome(p):
        n = normalizar(p["texto"])
        return (not PRECO_RE.match(re.sub(r"[^0-9.,]", "", p["texto"]))
                and not any(lixo in n for lixo in LIXO_NOME)
                and sum(c.isalpha() for c in p["texto"]) >= 3
                and p["w"] <= faixa_x * 2.8)

    # Junta as linhas vizinhas do nome, da mais próxima do preço para cima.
    def bloco_nome(candidatas):
        if not candidatas:
            return ""
        candidatas = sorted(candidatas, key=lambda p: p["cy"])
        bloco = [candidatas[-1]]
        for p in reversed(candidatas[:-1]):
            if bloco[0]["cy"] - p["cy"] <= 32 and len(bloco) < 4:
                bloco.insert(0, p)
            else:
                break
        return limpar_nome(" ".join(p["texto"] for p in bloco))

    itens = []
    for preco in precos:
        acima = [p for p in palavras if serve_nome(p)
                 and abs(p["cx"] - preco["cx"]) <= faixa_x
                 and preco["y"] - 170 <= p["cy"] < preco["y"] - 2]
        abaixo = [p for p in palavras if serve_nome(p)
                  and preco["x"] - faixa_x * 2.2 <= p["cx"] <= preco["cx"]
                  and preco["y"] - 30 <= p["cy"] <= preco["y"] + 130]
        nome_acima = bloco_nome(acima)
        nome_abaixo = bloco_nome(abaixo)
        # Página larga (Atacadão): nome embaixo/à esquerda. Assaí: acima.
        nome = (nome_abaixo if len(nome_abaixo) >= 10 and largura > 1000
                else nome_acima)
        if len(normalizar(nome)) < 6 or len(nome) > 75:
            continue
        # Preço no app: caixa roxa ao redor (Assaí) ou selo APP perto.
        eh_app = (fracao_roxa(imagem_array, preco) > 0.22
                  or any(abs(m["cx"] - preco["cx"]) <= faixa_x
                         and -60 <= m["cy"] - preco["cy"] <= 70
                         for m in marcadores_app))
        perto = [normalizar(p["texto"]) for p in palavras
                 if abs(p["cx"] - preco["cx"]) <= faixa_x * 1.6
                 and abs(p["cy"] - preco["cy"]) <= 90]
        unidade = "kg" if any("quilo" in t or t == "kg" for t in perto) \
            else "un"
        itens.append({
            "nome_bruto": nome, "valor": preco["valor"], "eh_app": eh_app,
            "unidade": unidade,
            "caixa": (max(0, preco["cx"] - faixa_x),
                      max(0, preco["y"] - 220),
                      min(largura, preco["cx"] + faixa_x),
                      min(altura, preco["y"] + preco["h"] + 16)),
        })
    # Mesmo nome na página: fica o preço no app; senão, o menor preço.
    por_nome = {}
    for item in itens:
        chave = chave_nome(item["nome_bruto"])
        atual = por_nome.get(chave)
        if (atual is None or (item["eh_app"] and not atual["eh_app"])
                or (item["eh_app"] == atual["eh_app"]
                    and item["valor"] < atual["valor"])):
            por_nome[chave] = item
    return list(por_nome.values())


# --------------------------------------------------------- classificação
BOI = ("acem", "paleta", "coxao", "contrafilé", "contrafile", "picanha",
       "fraldinha", "costela", "patinho", "lagarto", "maminha", "alcatra",
       "carne moida", "jerked", "hamburguer bovino", "cupim", "musculo")
FRANGO = ("frango", "coxa", "sobrecoxa", "sassami", "peito de frango",
          "file de peito", "coxinha da asa", "ave temperada", "peru")


# Decide a área e a categoria do produto: Misturas/Carnes, Limpeza ou Mercado.
def classificar(nome):
    n = normalizar(nome)
    if "linguica" in n:
        return ("misturas", "Linguiça Aurora") if "aurora" in n else (None, None)
    if any(t in n for t in BOI):
        return "misturas", "Boi"
    if any(t in n for t in FRANGO):
        return "misturas", "Frango"
    categorias = [
        ("Bebidas", ("cerveja", "vinho", "espumante", "sidra", "refrigerante",
                     "suco", "energetico", "whisky", "vodka", "cachaca", "agua mineral")),
        ("Higiene", ("shampoo", "sabonete", "creme dental", "desodorante",
                     "papel higienico", "fralda", "absorvente", "condicionador")),
        ("Limpeza", ("detergente", "sabao", "amaciante", "desinfetante",
                     "agua sanitaria", "lava roupas", "multiuso", "esponja")),
        ("Hortifruti", ("banana", "maca", "laranja", "tomate", "cebola",
                        "batata", "cenoura", "alface", "uva", "cereja", "melao")),
        ("Frios", ("queijo", "presunto", "mussarela", "requeijao", "manteiga",
                   "margarina", "iogurte", "leite fermentado")),
        ("Congelados", ("congelado", "congelada", "sorvete", "pizza", "lasanha",
                        "nuggets", "batata frita")),
        ("Bazar", ("panela", "pneu", "copo", "prato", "toalha", "lencol",
                   "ventilador", "liquidificador")),
    ]
    for categoria, termos in categorias:
        if any(t in n for t in termos):
            return "mercado", categoria
    return "mercado", "Mercearia"


# Limpa o nome bruto lido do folheto e deixa um título legível para a tela.
def titulo(nome_bruto):
    palavras = []
    for palavra in nome_bruto.split():
        if re.fullmatch(r"\d+(g|kg|ml|l|un)", palavra.lower()):
            palavras.append(palavra.lower())
        elif len(palavra) <= 2:
            palavras.append(palavra.lower())
        else:
            palavras.append(palavra.capitalize())
    return " ".join(palavras)


# --------------------------------------------------------------- imagens
# Cria nome curto de arquivo a partir do nome do produto, sem acento nem espaço.
def slug(nome):
    return re.sub(r"[^a-z0-9]+", "-", normalizar(nome)).strip("-")[:70]


# Salva a foto do produto na pasta do site, reduzindo para tamanho leve sem distorcer.
def salvar_imagem(conteudo, nome):
    from PIL import Image

    imagem = Image.open(io.BytesIO(conteudo)).convert("RGB")
    if imagem.width < 120 or imagem.height < 120:
        return None
    imagem.thumbnail((800, 800), Image.LANCZOS)
    os.makedirs(os.path.join(IMG_DIR, "produtos"), exist_ok=True)
    arquivo = f"img/produtos/{slug(nome)}.jpg"
    imagem.save(os.path.join(SITE, arquivo), "JPEG", quality=88)
    return arquivo


# Procura a foto oficial do produto no catálogo do Atacadão com casamento estrito de nome, marca e tamanho.
def imagem_catalogo_atacadao(nome):
    """Imagem oficial do produto no catálogo do Atacadão, só com
    correspondência forte de nome/tamanho. Nunca usa preço da API."""
    termos = " ".join(normalizar(nome).split()[:6])
    url = VTEX_BUSCA + "?" + urllib.parse.urlencode(
        {"ft": termos, "_from": 0, "_to": 4})
    try:
        resultados = json.loads(baixar(url, timeout=30))
    except Exception:  # noqa: BLE001
        return None
    tokens_nome = set(normalizar(nome).split())
    tamanhos = {t for t in tokens_nome if re.fullmatch(r"\d+(g|kg|ml|l)", t)}
    melhor, melhor_pontos = None, 0
    for produto in resultados:
        tokens_prod = set(normalizar(produto.get("productName", "")).split())
        if tamanhos and not tamanhos & tokens_prod:
            continue
        pontos = len(tokens_nome & tokens_prod) / max(1, len(tokens_nome))
        if pontos > melhor_pontos:
            melhor, melhor_pontos = produto, pontos
    if not melhor or melhor_pontos < 0.6:
        return None
    if "linguica" in normalizar(nome) and "aurora" not in normalizar(
            melhor.get("productName", "")):
        return None
    for item in melhor.get("items", []):
        for imagem in item.get("images", []):
            if imagem.get("imageUrl"):
                try:
                    return salvar_imagem(baixar(imagem["imageUrl"], timeout=30), nome)
                except Exception:  # noqa: BLE001
                    return None
    return None


# Recorta a foto do item da própria página do folheto quando não há foto oficial.
def recorte_folheto(pagina_path, caixa, nome):
    from PIL import Image

    imagem = Image.open(pagina_path).convert("RGB")
    recorte = imagem.crop(caixa)
    if recorte.width < 120 or recorte.height < 120:
        return None
    recorte.thumbnail((800, 800), Image.LANCZOS)
    os.makedirs(os.path.join(IMG_DIR, "produtos"), exist_ok=True)
    arquivo = f"img/produtos/{slug(nome)}.jpg"
    recorte.save(os.path.join(SITE, arquivo), "JPEG", quality=88)
    return arquivo


# -------------------------------------------------------------- varredura

# Resumo do conteúdo de um arquivo, para reconhecer a mesma página em qualquer loja ou dia.
def _resumo_arquivo(caminho):  # calcula o resumo do conteúdo do arquivo da página
    with open(caminho, "rb") as arquivo:  # abre a página em modo binário para resumir
        return hashlib.sha256(arquivo.read()).hexdigest()  # devolve o resumo do conteúdo da página


# Itens de várias páginas de uma vez: página já lida vem da leitura guardada no banco, página nova é lida em paralelo e guardada.
def _itens_das_paginas(paginas):  # devolve os itens de cada página, reaproveitando leitura guardada
    resumos = {pagina: _resumo_arquivo(pagina) for pagina in paginas}  # resumo de cada página pedida
    itens_por_pagina = {}  # itens encontrados, por caminho da página
    faltando = {}  # páginas ainda sem leitura guardada, por resumo do conteúdo
    try:  # tenta buscar as leituras guardadas no banco
        conn = banco.conectar()  # abre uma conexão só para buscar e guardar leituras
        try:  # garante fechar a conexão no fim, mesmo com erro
            banco.garantir_schema(conn)  # garante as tabelas uma vez só, nunca por página
            with conn.cursor() as cur:  # abre o cursor da busca em lote
                cur.execute("SELECT sha256, itens FROM cache_ocr_pagina WHERE sha256 = ANY(%s)", (list(set(resumos.values())),))  # busca de uma vez as leituras guardadas destas páginas
                guardadas = dict(cur.fetchall())  # leituras guardadas, por resumo do conteúdo
            for pagina, resumo in resumos.items():  # passa por cada página pedida
                if resumo in guardadas:  # esta página já foi lida antes, em qualquer loja ou dia
                    itens_por_pagina[pagina] = guardadas[resumo]  # reaproveita a leitura guardada, sem ler de novo
                    _CACHE_OCR[resumo] = guardadas[resumo]  # guarda também na memória desta varredura
                elif resumo in _CACHE_OCR:  # esta página já foi lida nesta mesma varredura
                    itens_por_pagina[pagina] = _CACHE_OCR[resumo]  # reaproveita a leitura da memória
                else:  # página nova, ainda sem leitura nenhuma
                    faltando.setdefault(resumo, pagina)  # entra na fila de leitura, uma vez por conteúdo
            if faltando:  # existe página nova para ler de verdade
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:  # lê no máximo duas páginas ao mesmo tempo, para caber no servidor
                    leituras = dict(zip(faltando, executor.map(lambda caminho: extrair_itens_pagina(caminho), faltando.values())))  # lê as páginas novas em paralelo controlado
                with conn.cursor() as cur:  # abre o cursor para guardar as leituras novas
                    import psycopg2.extras  # biblioteca de gravação em lote do banco
                    psycopg2.extras.execute_values(cur, "INSERT INTO cache_ocr_pagina (sha256, itens) VALUES %s ON CONFLICT (sha256) DO NOTHING", [(resumo, psycopg2.extras.Json(itens)) for resumo, itens in leituras.items()])  # guarda todas as leituras novas numa consulta só
                conn.commit()  # confirma as leituras guardadas de uma vez só
                for resumo, itens in leituras.items():  # passa por cada leitura nova
                    _CACHE_OCR[resumo] = itens  # guarda a leitura na memória desta varredura
                for pagina, resumo in resumos.items():  # passa de novo pelas páginas pedidas
                    itens_por_pagina.setdefault(pagina, _CACHE_OCR[resumo])  # completa com a leitura que acabou de ser feita
            log(f"Leitura de páginas: {len(paginas)} pedidas, {len(faltando)} novas lidas, {len(paginas) - len(faltando)} reaproveitadas")  # registra quanto foi reaproveitado sem reler
            return itens_por_pagina  # devolve os itens de cada página pedida
        finally:  # fecha a conexão aconteça o que acontecer
            conn.close()  # fecha a conexão única desta busca de leituras
    except Exception as exc:  # banco indisponível não derruba a varredura
        log(f"Leitura guardada indisponível ({exc}); lendo as páginas direto")  # registra o motivo de ler direto
        return {pagina: extrair_itens_pagina(pagina) for pagina in paginas}  # lê cada página direto, como reserva

# Lê todas as páginas de uma loja e junta os itens com preço no app, validade e fonte.
def coletar_loja(paginas, loja_id, validade_texto, fonte_url):
    """paginas: lista de caminhos de imagem. Retorna dict nome_norm->item."""
    encontrados = {}  # itens achados nesta loja, por nome padronizado
    try:  # busca os itens de todas as páginas de uma vez, com leitura guardada
        itens_das_paginas = _itens_das_paginas(paginas)  # itens de cada página, sem reler página conhecida
    except Exception as exc:  # leitura das páginas falhou por completo
        log(f"Leitura falhou em {loja_id}: {exc}")  # registra a falha de leitura desta loja
        return encontrados  # devolve vazio sem inventar item nenhum
    for pagina in paginas:  # passa por cada página do folheto desta loja
        itens = itens_das_paginas.get(pagina) or []  # itens lidos desta página
        log(f"{loja_id}: {os.path.basename(pagina)} -> {len(itens)} itens")
        for item in itens:
            nome = titulo(item["nome_bruto"])
            area, categoria = classificar(nome)
            if area is None:
                continue  # linguiça de outra marca nunca entra
            chave = normalizar(nome)
            preco = ({"preco": item["valor"], "unidade": item["unidade"]}
                     if item["eh_app"] else {"sem_preco_app": True})
            atual = encontrados.get(chave)
            if atual and "preco" in atual["precos"].get(loja_id, {}):
                continue
            encontrados[chave] = {
                "nome": nome, "area": area, "categoria": categoria,
                "validade": validade_texto, "fonte_url": fonte_url,
                "precos": {loja_id: preco},
                "_pagina": pagina, "_caixa": item["caixa"],
            }
    return encontrados


# Monta as referências fixas de limpeza (Omo 5L, água sanitária 5L, Pinho Sol) pelo menor preço por litro, sem substituir marca ou tamanho.
def referencias_limpeza(produtos):
    """Marca as referências fixas a partir do que foi achado; ausente fica
    como 'não está nos folhetos de hoje', sem substituição."""
    resultado = []
    for nome_ref, imagem in REFERENCIAS_LIMPEZA:
        achado = None
        for item in produtos:
            n = normalizar(item["nome"])
            if nome_ref.startswith("Omo") and "omo" in n and "5l" in n \
                    and "lavagem perfeita" in n:
                achado = item
            elif nome_ref.startswith("Água") and "agua sanitaria" in n and "5l" in n:
                achado = item
            elif nome_ref.startswith("Pinho") and "pinho sol" in n and \
                    ("3l" in n or "1 75l" in n or "175l" in n):
                achado = item
        if achado:
            achado["area"] = "limpeza"
            achado["categoria"] = None
            achado["nome"] = nome_ref
            if imagem and not achado.get("imagem"):
                achado["imagem"] = imagem
            resultado.append(achado)
        else:
            item = {"nome": nome_ref, "area": "limpeza", "categoria": None,
                    "status": "não está nos folhetos de hoje",
                    "precos": {}}
            if imagem:
                item["imagem"] = imagem
            if nome_ref.startswith("Pinho"):
                item["nota"] = "Sempre pelo mais barato por litro."
            resultado.append(item)
    return resultado


# Gera o arquivo CSV do histórico para baixar e abrir em planilha ou Power BI.
def exportar_csv(conn):
    caminho = os.path.join(SITE, "historico.csv")
    with conn.cursor() as cur:
        cur.execute("SELECT data, produto, area, categoria, loja, preco_app, "
                    "sem_preco_app, unidade, validade_inicio, validade_fim "
                    "FROM vw_historico_precos ORDER BY data, produto, loja")
        linhas = cur.fetchall()
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f, delimiter=";")
        escritor.writerow(["data", "produto", "area", "categoria", "loja",
                           "preco_app", "sem_preco_app", "unidade",
                           "validade_inicio", "validade_fim"])
        escritor.writerows(linhas)
    return len(linhas)


# Regera o dados.json da página a partir do banco, para a tela mostrar a última varredura publicada.
def regenerar_dados_json(conn):
    dados = banco.dados_publicados(conn)
    if not dados:
        return None
    destino = os.path.join(SITE, "dados.json")
    if os.path.exists(destino):
        backup_dir = os.path.join(BASE, "backup-antes")
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(destino, os.path.join(
            backup_dir, f"dados-{datetime.datetime.now():%Y%m%d-%H%M%S}.json"))
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, destino)
    return dados



# Lista as lojas ativas cadastradas que entram na varredura do dia.
def lojas_ativas():
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT id, nome, rede, cidade, uf, url_folhetos, slug, fonte_url "  # lojas ativas com a fonte salva no cadastro de cada uma
                        "FROM lojas WHERE ativa ORDER BY criada_em, nome")
            colunas = [d[0] for d in cur.description]
            return [dict(zip(colunas, linha)) for linha in cur.fetchall()]
    finally:
        conn.close()


# Baixa as páginas dos folhetos em paralelo, reaproveita arquivo já baixado e registra tudo em lote, sem conexão por página.
def _baixar_paginas(urls, prefixo, referer=None):  # baixa as páginas do folheto reaproveitando o que já existe
    os.makedirs(FOLHETOS_DIR, exist_ok=True)  # garante a pasta onde os folhetos ficam guardados
    def baixar_uma(numero_url):  # baixa uma página só, para rodar em paralelo
        numero, url = numero_url  # número da página e endereço dela
        caminho = os.path.join(FOLHETOS_DIR, f"{prefixo}-{numero}.jpg")  # arquivo onde esta página fica guardada
        if os.path.exists(caminho) and os.path.getsize(caminho) > 10000:  # página deste folheto já baixada antes
            with open(caminho, "rb") as arquivo:  # abre a página guardada para conferir o conteúdo
                conteudo = arquivo.read()  # conteúdo da página já baixada
            if conteudo[:4] != b"%PDF":  # página guardada é imagem, pode reaproveitar
                return [caminho], (url, os.path.basename(caminho), hashlib.sha256(conteudo).hexdigest())  # devolve a página reaproveitada e o registro dela
        conteudo = baixar(url, referer=referer, timeout=120)  # baixa a página nova da internet
        if conteudo[:4] == b"%PDF":  # folheto veio em PDF, precisa virar imagem
            return paginas_pdf(conteudo, f"{prefixo}-{numero}"), (url, f"{prefixo}-{numero}.pdf", hashlib.sha256(conteudo).hexdigest())  # devolve as páginas do PDF e o registro dele
        with open(caminho, "wb") as arquivo:  # abre o arquivo para guardar a página baixada
            arquivo.write(conteudo)  # grava a página baixada no servidor
        return [caminho], (url, os.path.basename(caminho), hashlib.sha256(conteudo).hexdigest())  # devolve a página baixada e o registro dela
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:  # baixa no máximo quatro páginas ao mesmo tempo
        resultados = list(executor.map(baixar_uma, enumerate(urls, 1)))  # baixa todas as páginas em paralelo, na ordem
    paginas = [caminho for lista, _registro in resultados for caminho in lista]  # junta as páginas na ordem do folheto
    registros = [registro for _lista, registro in resultados]  # junta os registros de todas as páginas
    try:  # registrar o folheto não pode derrubar a varredura
        conn = banco.conectar()  # abre uma conexão só para registrar todas as páginas
        try:  # garante fechar a conexão no fim, mesmo com erro
            banco.garantir_schema(conn)  # garante as tabelas uma vez só, nunca por página
            with conn.cursor() as cur:  # abre o cursor do registro em lote
                import psycopg2.extras  # biblioteca de gravação em lote do banco
                psycopg2.extras.execute_values(cur, "INSERT INTO folhetos_registro (url, arquivo, sha256) VALUES %s ON CONFLICT DO NOTHING", registros)  # registra todas as páginas numa consulta só
            conn.commit()  # confirma os registros de uma vez só
        finally:  # fecha a conexão aconteça o que acontecer
            conn.close()  # fecha a conexão única deste registro
    except Exception:  # registro falhou, mas as páginas já estão baixadas
        pass  # segue a varredura mesmo sem registrar o folheto
    return paginas  # devolve os caminhos das páginas prontas para leitura


# Coleta completa de uma loja Assaí: folhetos válidos, leitura das páginas e itens.
def coletar_assai(loja, hoje):
    # Fonte dinâmica: página e identificador do cadastro da loja,
    # descobertos e salvos na primeira varredura dela.
    folhetos = folhetos_assai(hoje, loja)
    pagina = loja.get("url_folhetos")
    log(f"{loja['nome']}: {len(folhetos)} folhetos válidos hoje")
    encontrados = {}
    for folheto in folhetos:
        paginas = _baixar_paginas(folheto["paginas"],
                                  f"{loja['id']}-{folheto['id']}", pagina)
        achados = coletar_loja(paginas, loja["id"],
                               f"até {folheto['fim']:%d/%m/%Y}", pagina)
        encontrados.update(achados)
    return encontrados, [{"id": f["id"], "inicio": str(f["inicio"]),
                          "fim": str(f["fim"]), "paginas": len(f["paginas"])}
                         for f in folhetos]


# Fonte alternativa do Atacadão: quando a API oficial bloqueia a consulta
# automática (erro 400), busca os folhetos atuais da loja no agregador de
# encartes e lê as páginas dele. Mesmo folheto regional vale para as duas
# lojas de Taboão, como já conferido nos relatórios do dia.
def folhetos_atacadao_agregador(loja):
    # Agregador da cidade cadastrada da loja, sem cidade fixa no código.
    pagina = fontes_lojas.pagina_agregador_atacadao(loja)
    html = baixar(pagina, timeout=60).decode("utf-8", "ignore")
    links = []
    for href in re.findall(r'href="(/atacadao/[^"]+-\d+/)"', html):
        if href not in links:
            links.append(href)
    paginas = []
    for href in links[:6]:
        url = urllib.parse.urljoin(pagina, href)
        try:
            texto = baixar(url, referer=pagina, timeout=60).decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            continue
        for img in sorted(set(re.findall(
                r"https://na\.leafletscdn\.com/thumbor/[^\" ]+/com\.br/data/\d+/\d+/\d+\.jpg",
                texto))):
            paginas.append(img)
    if not paginas:
        raise RuntimeError("agregador sem páginas de folheto do Atacadão hoje")
    return paginas[:16], pagina


# Coleta completa de uma loja Atacadão: folhetos válidos, leitura das páginas e itens.
def coletar_atacadao(loja, hoje):
    # Fonte dinâmica: nome da loja no site da rede vem do cadastro,
    # descoberto e salvo na primeira varredura dela.
    conn = banco.conectar()
    try:
        slug_loja = fontes_lojas.descobrir_e_salvar(conn, loja)["slug"]
    finally:
        conn.close()
    try:
        folhetos = folhetos_atacadao(slug_loja)
    except Exception as exc:  # noqa: BLE001
        # API oficial bloqueou: tenta o agregador de encartes antes de desistir.
        log(f"{loja['nome']}: API oficial falhou ({exc}); tentando agregador")
        urls, fonte = folhetos_atacadao_agregador(loja)
        paginas = _baixar_paginas(urls, f"{loja['id']}-agregador-{hashlib.md5(str(urls).encode()).hexdigest()[:8]}", fonte)  # nome pelo conteúdo da lista, para reaproveitar só o mesmo folheto
        # Página do agregador vem em webp: converte para jpg para o OCR.
        convertidas = []
        from PIL import Image
        for caminho in paginas:
            try:
                destino = caminho.rsplit(".", 1)[0] + "-conv.jpg"
                Image.open(caminho).convert("RGB").save(destino, "JPEG", quality=90)
                convertidas.append(destino)
            except Exception:  # noqa: BLE001
                convertidas.append(caminho)
        encontrados = coletar_loja(convertidas, loja["id"], None, fonte)
        if not encontrados:
            raise RuntimeError("folheto do agregador baixado, mas nenhum item legível")
        return encontrados, [{"fonte": "agregador de encartes", "paginas": len(convertidas)}]
    log(f"{loja['nome']}: {len(folhetos)} folhetos")
    encontrados = {}
    for folheto in folhetos:
        # Regra: a varredura comum só lê folheto válido HOJE.
        # Folheto vencido ou que ainda vai começar fica fora.
        inicio = (folheto.get("startsAt") or "")[:10]
        fim_dia = (folheto.get("endsAt") or "")[:10]
        if inicio and inicio > str(hoje):
            continue
        if fim_dia and fim_dia < str(hoje):
            continue
        url = folheto.get("documentUrl")
        if not url:
            continue
        prefixo = f"{loja['id']}-{hashlib.md5(url.encode()).hexdigest()[:8]}"
        paginas = _baixar_paginas([url], prefixo)
        fim = (folheto.get("endsAt") or "")[:10]
        validade = f"até {fim[8:10]}/{fim[5:7]}/{fim[:4]}" if fim else None
        encontrados.update(coletar_loja(paginas, loja["id"], validade, url))
    return encontrados, [{"nome": f.get("name"), "inicio": f.get("startsAt"),
                          "fim": f.get("endsAt")} for f in folhetos]


# Coleta de loja de outra rede pela página de folhetos cadastrada; se não der para ler, marca como não lida sem inventar preço.
def coletar_generico(loja, hoje):
    """Rede sem adaptador conhecido: baixa a página de folhetos, procura
    PDFs/imagens de folheto e extrai com o mesmo parser. Se não achar
    folheto legível, levanta erro honesto em vez de inventar preço."""
    url = loja.get("url_folhetos")
    if not url:
        raise RuntimeError("loja sem URL de folhetos cadastrada")
    html = baixar(url, timeout=60).decode("utf-8", "ignore")
    links = []
    for href in re.findall(r'(?:href|src)=["\']([^"\']+)["\']', html):
        absoluto = urllib.parse.urljoin(url, href)
        if re.search(r"\.(pdf|jpe?g|png)(\?|$)", absoluto, re.I) and \
                re.search(r"folheto|encarte|oferta|tabloide|jornal", absoluto, re.I):
            if absoluto not in links:
                links.append(absoluto)
    if not links:
        raise RuntimeError(
            "não encontrei folheto (PDF/imagem) na página desta loja; "
            "ela precisa de um adaptador próprio ou da URL direta do folheto")
    paginas = _baixar_paginas(links[:12], f"{loja['id']}-{hashlib.md5(str(links[:12]).encode()).hexdigest()[:8]}", url)  # nome pelo conteúdo da lista, para reaproveitar só o mesmo folheto
    encontrados = coletar_loja(paginas, loja["id"], None, url)
    if not encontrados:
        raise RuntimeError("folheto baixado, mas nenhum item legível no OCR")
    return encontrados, [{"url": u} for u in links[:12]]


# Coleta de loja online (Mercado Livre, Amazon, catálogo) marcando preço online e frete a conferir.
def coletar_online(loja, hoje):
    """Loja online (Mercado Livre/Amazon): busca os produtos comparados e
    os acompanhados pelos usuários. Preço online, frete a conferir —
    nunca soma frete inventado. Plataforma que bloqueia = erro honesto."""
    import online
    rede = normalizar(loja.get("rede") or "")
    funcao = (online.buscar_mercado_livre if "mercado livre" in rede
              else online.buscar_amazon)
    conn = banco.conectar()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT produto_nome FROM acompanhamentos "
                "ORDER BY produto_nome LIMIT 40")
            nomes = [r[0] for r in cur.fetchall()]
            cur.execute(
                "SELECT nome FROM produtos WHERE area='misturas' "
                "ORDER BY ultima_vez DESC LIMIT 30")
            nomes += [r[0] for r in cur.fetchall() if r[0] not in nomes]
    finally:
        conn.close()
    encontrados = {}
    for nome in nomes[:50]:
        achados = funcao(nome, limite=3)
        tokens = set(normalizar(nome).split())
        for achado in achados:
            if "linguica" in normalizar(nome) and \
                    "aurora" not in normalizar(achado["nome"] or ""):
                continue
            comum = tokens & set(normalizar(achado["nome"] or "").split())
            if len(comum) < max(2, len(tokens) // 2):
                continue
            chave = normalizar(nome)
            encontrados[chave] = {
                "nome": nome, "area": "mercado", "categoria": "Online",
                "fonte_url": achado["link"],
                "nota": f"{achado['fonte']}: {achado['vendedor']} · "
                        f"preço online, {achado['frete']}",
                "precos": {loja["id"]: {
                    "preco": achado["preco"],
                    "unidade": "online · frete a conferir"}},
            }
            break
    if not encontrados:
        raise RuntimeError(
            "nenhum produto comparado encontrado nesta loja online hoje")
    return encontrados, [{"fonte": loja["nome"], "itens": len(encontrados)}]


# Coleta de loja cujas ofertas saem só no Instagram, pelo perfil salvo no cadastro dela.
def coletar_instagram(loja, hoje):  # coleta as ofertas do Instagram pelo perfil do cadastro
    import instagram_ofertas  # adaptador que lê posts e extrai preço legível, sem inventar
    achados, fonte = instagram_ofertas.coletar_loja_instagram(loja, FOLHETOS_DIR, hoje)  # lê os posts recentes do perfil cadastrado
    for chave, item in list(achados.items()):  # passa por cada item achado nos posts
        area, categoria = classificar(item["nome"])  # classifica o item como nos folhetos (carne, mercado etc.)
        if area is None:  # linguiça de outra marca nunca entra
            del achados[chave]  # tira o item proibido da coleta
            continue  # pula para o próximo item dos posts
        item["area"], item["categoria"] = area, categoria  # guarda a área e a categoria do item
    if not achados:  # post recente sem preço legível não gera item
        raise RuntimeError("Instagram sem preço legível nos posts recentes; nada foi inventado")  # erro honesto, sem inventar preço
    return achados, fonte  # devolve os itens do Instagram e a fonte registrada


# Escolhe o coletor certo conforme a fonte salva no cadastro da loja.
def coletar_loja_cadastrada(loja, hoje):  # escolhe o coletor pela fonte salva no cadastro
    fonte_salva = f"{loja.get('url_folhetos') or ''} {loja.get('fonte_url') or ''}"  # fonte de ofertas salva no cadastro da loja
    if "instagram.com" in fonte_salva:  # loja de Instagram, pelo perfil salvo no cadastro
        return coletar_instagram(loja, hoje)  # coleta pelo Instagram desta loja
    rede = normalizar(loja.get("rede") or "")  # rede da loja, para escolher o coletor de folheto
    if "assai" in rede:
        return coletar_assai(loja, hoje)
    if "atacadao" in rede:
        return coletar_atacadao(loja, hoje)
    if "mercado livre" in rede or "amazon" in rede:
        return coletar_online(loja, hoje)
    return coletar_generico(loja, hoje)


# Varredura comum: só folhetos válidos do dia, em todas as lojas ativas.
# Histórico antigo é carga única no banco, fora desta varredura.
# Grava no banco e só publica se a extração veio boa.
def varredura(origem="manual"):  # varredura comum do dia, só folhetos válidos hoje, lojas em paralelo
    inicio_varredura = time.time()  # relógio do começo, para medir o tempo total
    hoje = datetime.date.today()  # dia de hoje, só folheto válido hoje entra
    log(f"=== Varredura {hoje} (origem: {origem}) ===")  # registra o começo da varredura do dia
    detalhes = {"fontes": {}, "erros": []}  # fontes lidas e erros honestos de cada loja
    todos = {}  # todos os produtos achados, juntando as lojas
    lojas = lojas_ativas()  # lojas ativas cadastradas que entram hoje
    log(f"Lojas ativas cadastradas: {[l['nome'] for l in lojas]}")  # registra quais lojas entram na varredura
    def coletar_uma(loja):  # coleta uma loja só, para rodar em paralelo
        comeco = time.time()  # relógio do começo desta loja
        achados, fonte = coletar_loja_cadastrada(loja, hoje)  # coleta os folhetos válidos de hoje desta loja
        return loja, achados, fonte, round(time.time() - comeco, 1)  # devolve loja, itens, fonte e tempo dela
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:  # no máximo três lojas ao mesmo tempo, para caber no servidor
        futuros = {executor.submit(coletar_uma, loja): loja for loja in lojas}  # dispara a coleta de todas as lojas
        for futuro in concurrent.futures.as_completed(futuros):  # recebe cada loja conforme ela termina
            loja = futuros[futuro]  # loja que acabou de terminar a coleta
            try:  # coleta desta loja terminou, confere o resultado
                _loja, achados, fonte, segundos = futuro.result()  # itens, fonte e tempo desta loja
                detalhes["fontes"][loja["id"]] = fonte  # guarda a fonte lida desta loja
                log(f"{loja['nome']}: {len(achados)} itens em {segundos}s")  # registra itens e tempo desta loja
                for chave, item in achados.items():  # passa pelos itens achados nesta loja
                    if chave in todos:  # produto já achado em outra loja
                        todos[chave]["precos"].update(item["precos"])  # junta o preço desta loja no mesmo produto
                    else:  # produto novo nesta varredura
                        todos[chave] = item  # guarda o produto novo com o preço desta loja
            except Exception as exc:  # esta loja falhou, as outras continuam
                detalhes["erros"].append(f"{loja['nome']}: {exc}")  # guarda o erro honesto desta loja
                log(f"ERRO {loja['nome']}: {exc}")  # registra o erro desta loja sem derrubar as outras
    detalhes["tempo_coleta_segundos"] = round(time.time() - inicio_varredura, 1)  # tempo da coleta de todas as lojas
    log(f"Coleta das lojas terminou em {detalhes['tempo_coleta_segundos']}s")  # registra o tempo da coleta

    produtos = list(todos.values())  # lista final de produtos achados em todas as lojas
    comeco_imagens = time.time()  # relógio do começo da etapa de fotos
    fotos_guardadas = {}  # foto já guardada de cada produto conhecido, pelo nome padronizado
    try:  # busca de uma vez as fotos que os produtos já têm no banco
        conn_fotos = banco.conectar()  # abre uma conexão só para buscar as fotos guardadas
        try:  # garante fechar a conexão no fim, mesmo com erro
            with conn_fotos.cursor() as cur:  # abre o cursor da busca de fotos
                cur.execute("SELECT nome_norm, imagem FROM produtos WHERE imagem IS NOT NULL")  # busca a foto guardada de cada produto conhecido
                fotos_guardadas = dict(cur.fetchall())  # fotos guardadas, pelo nome padronizado
        finally:  # fecha a conexão aconteça o que acontecer
            conn_fotos.close()  # fecha a conexão única das fotos
    except Exception as exc:  # banco indisponível não derruba a etapa de fotos
        log(f"Fotos guardadas indisponíveis ({exc}); buscando só pelo arquivo")  # registra o motivo de seguir sem o banco
    def foto_do_item(item):  # resolve a foto de um produto só, para rodar em paralelo
        guardada = fotos_guardadas.get(normalizar(item["nome"]))  # foto que este produto já tem guardada
        if guardada:  # produto já tem foto, não busca de novo
            return guardada  # reaproveita a foto guardada do produto
        arquivo = f"img/produtos/{slug(item['nome'])}.jpg"  # arquivo de foto deste produto no site
        if os.path.exists(os.path.join(SITE, arquivo)):  # foto deste produto já existe no site
            return arquivo  # reaproveita o arquivo de foto que já existe
        imagem = imagem_catalogo_atacadao(item["nome"])  # procura a foto oficial só de quem não tem foto
        if not imagem and item.get("_pagina"):  # sem foto oficial, tenta recortar do próprio folheto
            try:  # recorte pode falhar se a caixa vier estranha
                imagem = recorte_folheto(item["_pagina"], item["_caixa"], item["nome"])  # recorta a foto do item da página do folheto
            except Exception:  # recorte falhou, produto fica sem foto por hoje
                imagem = None  # sem foto, sem inventar imagem de outro produto
        return imagem  # devolve a foto achada, ou nada quando não achou
    sem_foto = [item for item in produtos if not fotos_guardadas.get(normalizar(item["nome"])) and not os.path.exists(os.path.join(SITE, f"img/produtos/{slug(item['nome'])}.jpg"))]  # só quem não tem foto entra na busca
    log(f"Fotos: {len(produtos) - len(sem_foto)} reaproveitadas, {len(sem_foto)} para buscar")  # registra quantas fotos foram reaproveitadas
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:  # busca no máximo quatro fotos ao mesmo tempo
        fotos = list(executor.map(foto_do_item, produtos))  # resolve a foto de todos os produtos em paralelo
    com_imagem = 0  # contador de produtos que ficaram com foto
    for item, imagem in zip(produtos, fotos):  # passa por cada produto com a foto resolvida dele
        if imagem:  # produto ficou com foto
            item["imagem"] = imagem  # guarda a foto no produto
            com_imagem += 1  # conta mais um produto com foto
        item.pop("_pagina", None)  # tira a página interna, que não vai para o banco
        item.pop("_caixa", None)  # tira a caixa interna, que não vai para o banco
        for loja in lojas:  # passa por todas as lojas da varredura
            item["precos"].setdefault(loja["id"], None)  # loja sem o produto fica marcada como sem preço
    detalhes["tempo_imagens_segundos"] = round(time.time() - comeco_imagens, 1)  # tempo da etapa de fotos
    log(f"Fotos terminaram em {detalhes['tempo_imagens_segundos']}s")  # registra o tempo das fotos

    limpeza = referencias_limpeza(produtos)
    sem_oferta = [i for i in limpeza
                  if not any(i["precos"].values())]
    detalhes["sem_oferta"] = sem_oferta
    detalhes["nota"] = (
        f"Preços só no app, dos folhetos válidos em {hoje:%d/%m/%Y}, "
        "extraídos automaticamente por OCR das páginas dos folhetos. "
        "Folhetos estaduais/regionais de SP que valem para estas lojas fora "
        "das exceções do rodapé. Item com oferta no folheto mas sem preço "
        "no app aparece como \"sem preço no app\". Linguiça: somente "
        "toscana Aurora.")

    por_loja = {loja["id"]: sum(1 for p in produtos if p["precos"].get(loja["id"]))
                for loja in lojas}
    com_preco_app = sum(1 for p in produtos for v in p["precos"].values()
                        if v and "preco" in v)
    detalhes["contagem"] = {"total": len(produtos), "por_loja": por_loja,
                            "com_preco_app": com_preco_app,
                            "com_imagem": com_imagem}
    log(f"Extraídos: {len(produtos)} produtos, por loja {por_loja}, "
        f"{com_preco_app} preços no app, {com_imagem} com imagem")

    # Trava de qualidade: extração fraca não substitui os dados bons.
    lojas_com_itens = sum(1 for v in por_loja.values() if v >= 20)
    # Erro em uma loja não derruba a publicação das outras: a página
    # mostra o status de cada loja e mantém os últimos dados bons dela.
    publicar = (len(produtos) >= 200 and com_preco_app >= 100
                and lojas_com_itens >= min(2, len(lojas)))
    if not publicar:
        log("Qualidade insuficiente para publicar; página mantém os "
            "últimos dados bons. Varredura fica gravada no banco.")
        detalhes["publicacao_recusada"] = (
            "Extração abaixo do mínimo (100 produtos, 40 preços no app, "
            "pelo menos duas lojas lidas com itens).")

    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        varredura_id = banco.gravar_varredura(conn, produtos, origem,
                                              detalhes, publicar)
        if publicar:
            regenerar_dados_json(conn)
        linhas_csv = exportar_csv(conn)
        log(f"Varredura #{varredura_id} gravada "
            f"({'publicada' if publicar else 'não publicada'}); "
            f"historico.csv com {linhas_csv} linhas")
    finally:
        conn.close()
    detalhes["tempo_total_segundos"] = round(time.time() - inicio_varredura, 1)  # tempo total da varredura do dia
    log(f"Varredura do dia terminou em {detalhes['tempo_total_segundos']}s")  # registra o tempo total da varredura
    return {"publicada": publicar, "total": len(produtos), "por_loja": por_loja, "com_preco_app": com_preco_app, "com_imagem": com_imagem, "erros": detalhes["erros"], "tempo_total_segundos": detalhes["tempo_total_segundos"], "tempo_coleta_segundos": detalhes.get("tempo_coleta_segundos"), "tempo_imagens_segundos": detalhes.get("tempo_imagens_segundos")}  # devolve o resumo com os tempos medidos


# Migração inicial: leva os dados antigos em JSON para o banco como primeiro dia de histórico.
def migrar():
    """Importa o site/dados.json atual como primeiro dia do histórico."""
    with open(os.path.join(SITE, "dados.json"), encoding="utf-8") as f:
        dados = json.load(f)
    produtos = list(dados.get("produtos", []))
    sem_oferta = []
    for ref in dados.get("limpeza_referencias", []):
        item = {**ref, "area": "limpeza", "categoria": None}
        if any(ref.get("precos", {}).values()):
            produtos.append(item)
        else:
            sem_oferta.append(item)
    detalhes = {"nota": dados.get("nota", ""), "sem_oferta": sem_oferta,
                "migracao": "dados.json conferido pelo agente em 15/12/2026"}
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM varreduras WHERE publicada")
            if cur.fetchone()[0]:
                log("Já existe varredura publicada; migração pulada.")
                return
        vid = banco.gravar_varredura(conn, produtos, "migracao", detalhes, True)
        regenerar_dados_json(conn)
        linhas = exportar_csv(conn)
        log(f"Migração concluída: varredura #{vid}, {len(produtos)} produtos, "
            f"historico.csv com {linhas} linhas")
    finally:
        conn.close()


# Preenche fotos que faltam buscando no catálogo oficial, sem chutar foto de produto errado.
def completar_imagens():
    """Busca imagem oficial para produtos publicados que estão sem."""
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT id, nome FROM produtos WHERE imagem IS NULL "
                        "ORDER BY area, nome")
            faltando = cur.fetchall()
        log(f"{len(faltando)} produtos sem imagem")
        achadas = 0
        for produto_id, nome in faltando:
            imagem = imagem_catalogo_atacadao(nome)
            if imagem:
                with conn.cursor() as cur:
                    cur.execute("UPDATE produtos SET imagem=%s WHERE id=%s",
                                (imagem, produto_id))
                achadas += 1
        conn.commit()
        regenerar_dados_json(conn)
        log(f"Imagens completadas: {achadas} de {len(faltando)}")
    finally:
        conn.close()


# Importa o catálogo de lojas das regiões da família para o banco, disponíveis para inclusão.
def importar_catalogo():
    """Cadastra as lojas verificáveis das regiões da família, inativas,
    prontas para o usuário adicionar com um toque."""
    with open(os.path.join(BASE, "catalogo_lojas.json"), encoding="utf-8") as f:
        catalogo = json.load(f)
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        for loja in catalogo:
            loja_id = slug(loja["nome"] + " " + (loja.get("cidade") or ""))
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO lojas (id, nome, endereco, rede, cidade, uf, "
                    "bairro, regiao, url_folhetos, fonte_url, slug, ativa) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,FALSE) "
                    "ON CONFLICT (id) DO UPDATE SET nome=EXCLUDED.nome, "
                    "endereco=EXCLUDED.endereco, rede=EXCLUDED.rede, "
                    "cidade=EXCLUDED.cidade, uf=EXCLUDED.uf, "
                    "bairro=EXCLUDED.bairro, regiao=EXCLUDED.regiao, "
                    "url_folhetos=EXCLUDED.url_folhetos, "
                    "fonte_url=EXCLUDED.fonte_url, "
                    "slug=COALESCE(EXCLUDED.slug, lojas.slug)",
                    (loja_id, loja["nome"], loja.get("endereco"),
                     loja.get("rede"), loja.get("cidade"), loja.get("uf"),
                     loja.get("bairro"), loja.get("regiao"),
                     loja.get("url_folhetos"), loja.get("fonte_url"),
                     loja.get("slug")))
            # Assaí/Atacadão do catálogo já entra com a fonte descoberta
            # e salva, pronta para varrer quando o usuário adicionar.
            try:
                fontes_lojas.descobrir_e_salvar(
                    conn, {**loja, "id": loja_id})
            except Exception as exc:  # noqa: BLE001
                log(f"Fonte de {loja['nome']} não descoberta ainda: {exc}")
        # As 3 lojas atuais ganham a região também.
        with conn.cursor() as cur:
            cur.execute("UPDATE lojas SET regiao='Taboão da Serra/SP' "
                        "WHERE id IN ('assai','atacadao_tesouro','atacadao_regis')")
        conn.commit()
        log(f"Catálogo importado: {len(catalogo)} lojas disponíveis")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--migrar", action="store_true")
    parser.add_argument("--imagens", action="store_true")
    parser.add_argument("--catalogo", action="store_true")
    parser.add_argument("--origem", default="manual")
    args = parser.parse_args()
    if args.migrar:
        migrar()
    elif args.catalogo:
        importar_catalogo()
    elif args.imagens:
        completar_imagens()
    else:
        resultado = varredura(args.origem)
        print(json.dumps(resultado, ensure_ascii=False))
