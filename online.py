"""Busca em fontes online (Mercado Livre, Amazon, catálogo Atacadão).

Respeita os limites das plataformas: uma consulta por vez, sem contornar
bloqueio. Se a plataforma recusar a leitura automática, a fonte volta
marcada como bloqueada — nenhum preço é inventado.
"""
# Papel no programa: buscar preço nas lojas online e no catálogo, sem inventar quando a plataforma bloqueia.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import json
import re
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


# Baixa uma página da internet identificando-se como navegador comum e devolve status e conteúdo.
def _get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


# Procura o termo no Mercado Livre e devolve as ofertas encontradas (preço, vendedor e link). Se bloquear, devolve marcado como bloqueado.
def buscar_mercado_livre(termo, limite=5):
    url = ("https://api.mercadolibre.com/sites/MLB/search?q="
           + urllib.parse.quote(termo) + f"&limit={limite}")
    status, corpo = _get(url)
    dados = json.loads(corpo)
    resultados = []
    for item in dados.get("results", [])[:limite]:
        vendedor = (item.get("seller") or {}).get("nickname") or "vendedor do Mercado Livre"
        resultados.append({
            "fonte": "Mercado Livre", "nome": item.get("title"),
            "preco": item.get("price"), "vendedor": vendedor,
            "link": item.get("permalink"),
            "frete": "frete a conferir",
            "tipo_preco": "preço online (sem frete)",
        })
    return resultados


# Procura o termo na Amazon Brasil e devolve as ofertas encontradas. Se bloquear, devolve marcado como bloqueado.
def buscar_amazon(termo, limite=5):
    url = "https://www.amazon.com.br/s?k=" + urllib.parse.quote(termo)
    status, corpo = _get(url)
    html = corpo.decode("utf-8", "ignore")
    if "captcha" in html.lower() or "s-result-item" not in html:
        raise RuntimeError("Amazon não entregou resultados para leitura automática")
    resultados = []
    blocos = re.split(r'data-asin="([A-Z0-9]{10})"', html)
    for i in range(1, len(blocos) - 1, 2):
        asin, bloco = blocos[i], blocos[i + 1][:6000]
        nome = re.search(r'<h2[^>]*>.*?<span[^>]*>([^<]+)</span>', bloco, re.S)
        preco = re.search(r'a-price-whole">([\d.]+)<.*?a-price-fraction">(\d+)',
                          bloco, re.S)
        if not nome or not preco:
            continue
        valor = float(preco.group(1).replace(".", "") + "." + preco.group(2))
        resultados.append({
            "fonte": "Amazon", "nome": nome.group(1).strip(),
            "preco": valor, "vendedor": "Amazon / vendedor do anúncio",
            "link": f"https://www.amazon.com.br/dp/{asin}",
            "frete": "frete a conferir",
            "tipo_preco": "preço online (sem frete)",
        })
        if len(resultados) >= limite:
            break
    if not resultados:
        raise RuntimeError("Amazon não entregou preços legíveis")
    return resultados


# Procura o termo no catálogo online do Atacadão e devolve preço e link de cada item.
def buscar_atacadao_catalogo(termo, limite=5):
    url = ("https://new.atacadao.com.br/api/catalog_system/pub/products/"
           "search?ft=" + urllib.parse.quote(termo) + "&_from=0&_to=9")
    status, corpo = _get(url)
    dados = json.loads(corpo)
    resultados = []
    for produto in dados[:limite]:
        preco = None
        for item in produto.get("items", []):
            for seller in item.get("sellers", []):
                oferta = seller.get("commertialOffer") or {}
                if oferta.get("Price"):
                    preco = oferta["Price"]
                    break
            if preco:
                break
        if preco is None:
            continue
        resultados.append({
            "fonte": "Atacadão (catálogo online)",
            "nome": produto.get("productName"),
            "preco": preco, "vendedor": "Atacadão",
            "link": produto.get("link"),
            "frete": "retirada/entrega a conferir",
            "tipo_preco": "preço do catálogo online (não é preço no app)",
        })
    return resultados


FONTES = [
    ("Mercado Livre", buscar_mercado_livre),
    ("Amazon", buscar_amazon),
    ("Atacadão (catálogo online)", buscar_atacadao_catalogo),
]


# Consulta todas as fontes online de uma vez e junta os resultados para a busca fora dos folhetos.
def buscar_todas(termo):
    """Retorna (resultados, status_por_fonte). Fonte bloqueada é marcada,
    nunca contornada."""
    resultados, fontes = [], {}
    for nome, funcao in FONTES:
        try:
            achados = funcao(termo)
            resultados.extend(achados)
            fontes[nome] = f"{len(achados)} resultado(s)"
        except Exception as exc:  # noqa: BLE001
            fontes[nome] = f"não lida automaticamente: {exc}"
    return resultados, fontes


TERMOS_RELEVANTES = ["arroz 5kg", "feijão 1kg", "café 500g", "leite 1l",
                     "óleo de soja 900ml", "açúcar 1kg", "macarrão 500g",
                     "farinha de trigo 1kg", "frango inteiro", "ovo 30 unidades"]


# Traz os itens relevantes do catálogo online para aparecerem direto no app, sem esperar busca um a um.
def catalogo_relevantes(termo=None):
    """Produtos de mercado mais relevantes do catálogo online do
    Atacadão (ou busca dentro do catálogo), sem duplicar."""
    termos = [termo] if termo else TERMOS_RELEVANTES
    vistos, resultados = set(), []
    for t in termos:
        for item in buscar_atacadao_catalogo(t, limite=4):
            if item["nome"] in vistos:
                continue
            vistos.add(item["nome"])
            resultados.append(item)
    return resultados
