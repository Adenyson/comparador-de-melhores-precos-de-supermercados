# Adaptador de ofertas do Instagram.
#
# Algumas lojas não têm folheto em site nem em agregador: as ofertas saem
# só em post do Instagram (foto/carrossel/vídeo com o preço na imagem e,
# às vezes, na legenda). Este módulo lê esses posts e transforma em itens
# no mesmo formato que a varredura de folhetos grava no banco.
#
# Como os posts chegam aqui: o agente lê os posts recentes do perfil da
# loja (legenda, texto na tela/OCR da imagem e data) e grava um arquivo
# JSON com a lista de posts. Este adaptador recebe esse arquivo, extrai
# produto e preço do texto e devolve os itens prontos para gravar, com a
# fonte identificada como Instagram e a data do post.
#
# Regra da casa: preço que não dá para ler com confiança NÃO é inventado.
# Post sem preço legível simplesmente não gera item.

import datetime
import json
import re
import subprocess
import sys

# Perfis de ofertas conhecidos, por loja do catálogo.
PERFIS = {
    "west_boi_caetano_barrella_taboao_da_serra": "westboi_oficial",
    "mercado_santos_penedo": "mercadosantosolv",
}

# Preço brasileiro no texto: "R$ 39,90", "39,90/kg", "por 12,99".
PADRAO_PRECO = re.compile(
    r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})*,\d{2})\s*(/kg|/litro|/l|kg|un)?",
    re.IGNORECASE,
)


# Texto de um post: legenda + texto lido na imagem (OCR/visão), quando houver.
def texto_do_post(post):
    partes = [post.get("legenda") or post.get("post_caption") or ""]
    partes += post.get("texto_na_tela") or post.get("on_screen_text") or []
    partes.append(post.get("texto_ocr") or "")
    return "\n".join(p for p in partes if p)


# OCR de uma imagem de post já baixada, com o mesmo Tesseract da varredura.
def ocr_imagem(caminho):
    try:
        resultado = subprocess.run(
            ["tesseract", caminho, "stdout", "-l", "por"],
            capture_output=True, text=True, timeout=120, check=False,
        )
        return resultado.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


# Nome do produto: o trecho da linha antes do preço, limpo de enfeite.
def limpar_nome(trecho):
    nome = re.sub(r"[#@*_•·|]+", " ", trecho)
    nome = re.sub(r"\s+", " ", nome).strip(" -–—:;,.!¡¿?()[]")
    # Frases de chamada não são produto.
    if len(nome) < 3 or len(nome.split()) > 12:
        return None
    if re.search(r"oferta|promo|aproveite|corra|imperd", nome, re.IGNORECASE) \
            and len(nome.split()) <= 3:
        return None
    return nome[:1].upper() + nome[1:]


# Extrai (produto, preço, unidade) de um texto de post, linha por linha.
def extrair_itens(texto):
    itens = []
    for linha in texto.splitlines():
        for achado in PADRAO_PRECO.finditer(linha):
            valor = float(achado.group(1).replace(".", "").replace(",", "."))
            if valor <= 0 or valor > 10000:
                continue
            nome = limpar_nome(linha[:achado.start()])
            if not nome:
                continue
            unidade = (achado.group(2) or "un").lower().lstrip("/")
            itens.append({"nome": nome, "preco": valor, "unidade": unidade})
    return itens


# Converte os posts de uma loja em itens no formato da varredura.
def coletar_instagram(loja_id, posts):
    """posts: lista de dicts com legenda/texto_na_tela/texto_ocr, url e
    data (ISO ou 'AAAA-MM-DD HH:MM:SS'). Retorna dict por produto, no
    mesmo formato de coletar_loja: nome, area, categoria, nota, fonte_url
    e precos{loja_id: {preco, unidade}}."""
    perfil = PERFIS.get(loja_id, "")
    encontrados = {}
    for post in posts:
        texto = texto_do_post(post)
        if post.get("imagem"):
            texto += "\n" + ocr_imagem(post["imagem"])
        data = str(post.get("data") or post.get("created_at") or "")[:10]
        try:
            data_br = datetime.date.fromisoformat(data).strftime("%d/%m/%Y")
        except ValueError:
            data_br = data or "data não informada"
        for item in extrair_itens(texto):
            chave = item["nome"].lower()
            encontrados[chave] = {
                "nome": item["nome"],
                "area": "mercado",
                "categoria": "Instagram",
                "fonte_url": post.get("url"),
                "nota": f"Instagram @{perfil} · post de {data_br}",
                "precos": {loja_id: {
                    "preco": item["preco"],
                    "unidade": item["unidade"],
                }},
            }
    if not encontrados:
        raise RuntimeError(
            "nenhum preço legível nos posts do Instagram desta loja; "
            "nada foi inventado")
    return encontrados


if __name__ == "__main__":
    # Uso: python3 instagram_ofertas.py <loja_id> <posts.json>
    loja = sys.argv[1]
    with open(sys.argv[2], encoding="utf-8") as arquivo:
        lista_posts = json.load(arquivo)
    print(json.dumps(coletar_instagram(loja, lista_posts),
                     ensure_ascii=False, indent=2))
