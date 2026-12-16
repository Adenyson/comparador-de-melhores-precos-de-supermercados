#!/usr/bin/env python3
"""Fonte de folhetos de cada loja, dinâmica pelo cadastro.

Nenhuma loja fica fixa no código: a página de ofertas e o identificador
da loja na rede vêm do cadastro no banco (url_folhetos e slug). Quando
uma loja Assaí ou Atacadão nova é adicionada, a fonte é descoberta a
partir do cadastro e salva de volta, para a varredura já funcionar sem
editar código.

- Assaí: url_folhetos é a página da loja (ex.:
  https://www.assai.com.br/ofertas/sao-paulo/assai-sao-mateus) e slug é
  o identificador da loja no JSON de ofertas da rede (nid). Se o slug
  ainda não estiver salvo, ele é descoberto no JSON da rede procurando
  a loja pela página cadastrada.
- Atacadão: slug é o nome da loja no site da rede (storeName) e
  url_folhetos é a página da loja. Um é montado a partir do outro.
"""
# Papel no programa: descobrir e salvar a fonte de folhetos de cada loja
# a partir do cadastro dela, sem loja fixa no código.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import datetime
import json
import re
import unicodedata
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

# Endereço do JSON de ofertas da rede Assaí inteira (não é de uma loja:
# a loja entra pelo identificador salvo no cadastro dela).
ENDERECO_OFERTAS_ASSAI = (
    "https://www.assai.com.br/sites/default/files/static/ofertas_assai.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# Padroniza texto (minúsculas, sem acento) para comparar rede e cidade.
def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


# Transforma nome de cidade em pedaço de endereço (Taboão da Serra ->
# taboao-da-serra), para montar a página do agregador da cidade da loja.
def pedaco_endereco(texto):
    return _normalizar(texto).replace(" ", "-")


# Baixa arquivo ou página da internet com identificação de navegador.
def _baixar(url, referer=None, opener=None, timeout=60):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "*/*",
        **({"Referer": referer} if referer else {}),
    })
    abrir = opener.open if opener else urllib.request.urlopen
    with abrir(req, timeout=timeout) as resp:
        return resp.read()


# Baixa o JSON de ofertas da rede Assaí, com os cookies que o site pede.
def ofertas_assai(pagina_referencia=None):
    """JSON de ofertas da rede Assaí (todas as lojas e folhetos vigentes)."""
    jar = CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar))
    if pagina_referencia:
        _baixar(pagina_referencia, opener=opener)  # cookies do site
    hoje = datetime.date.today()
    bruto = _baixar(ENDERECO_OFERTAS_ASSAI + f"?{hoje:%Y%m%d%H%M}-1",
                    referer=pagina_referencia, opener=opener)
    return json.loads(bruto)


# Descobre a fonte de folhetos da loja a partir do cadastro dela.
def descobrir_fonte(loja):
    """Retorna dict com url_folhetos e slug da loja, descobertos do
    cadastro (rede, cidade, url_folhetos, slug). Levanta erro honesto
    quando o cadastro não tem o mínimo para achar a loja na rede."""
    rede = _normalizar(loja.get("rede"))
    url = (loja.get("url_folhetos") or "").strip() or None
    slug = str(loja.get("slug") or "").strip() or None

    if "assai" in rede:
        # slug numérico = identificador da loja no JSON da rede.
        if slug and not slug.isdigit() and not url:
            # Slug veio como caminho da página (ex.: sao-paulo/assai-x).
            url = "https://www.assai.com.br/ofertas/" + slug.strip("/")
            slug = None
        if not url:
            raise RuntimeError(
                f"{loja.get('nome')}: cadastre a página de ofertas da loja "
                "no site do Assaí para a varredura achar os folhetos dela")
        if not (slug and slug.isdigit()):
            caminho = urllib.parse.urlparse(url).path.rstrip("/")
            dados = ofertas_assai(url)
            achada = None
            for candidata in dados.get("lojas", []):
                if (candidata.get("url") or "").rstrip("/") == caminho:
                    achada = candidata
                    break
            if not achada:
                raise RuntimeError(
                    f"{loja.get('nome')}: página {caminho} não encontrada "
                    "no cadastro de ofertas do Assaí")
            slug = str(achada["nid"])
        return {"url_folhetos": url, "slug": slug}

    if "atacadao" in rede:
        if not slug and url:
            slug = (urllib.parse.parse_qs(
                urllib.parse.urlparse(url).query).get("storeName")
                or [None])[0]
        if not slug:
            raise RuntimeError(
                f"{loja.get('nome')}: cadastre o nome da loja no site do "
                "Atacadão (storeName) ou a página dela")
        if not url:
            url = f"https://new.atacadao.com.br/loja?storeName={slug}"
        return {"url_folhetos": url, "slug": slug}

    fonte_salva = f"{url or ''} {loja.get('fonte_url') or ''} {loja.get('instagram') or ''}"  # fonte salva no cadastro, incluindo perfil de Instagram
    achado_instagram = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", fonte_salva)  # procura o perfil de Instagram na fonte salva
    perfil_instagram = achado_instagram.group(1) if achado_instagram else (str(loja.get("instagram") or "").strip().lstrip("@") or None)  # perfil de Instagram do cadastro, quando existe
    if perfil_instagram:  # loja cujas ofertas saem no Instagram
        return {"url_folhetos": f"https://www.instagram.com/{perfil_instagram}", "slug": perfil_instagram}  # fonte dinâmica: endereço e perfil salvos no cadastro
    # Outras redes: a fonte é a página cadastrada, sem descoberta.
    return {"url_folhetos": url, "slug": slug}


# Descobre a fonte da loja e salva no cadastro, para não redescobrir sempre.
def descobrir_e_salvar(conn, loja):
    """Descobre a fonte da loja e grava url_folhetos/slug no banco quando
    mudarem. Retorna a fonte pronta para a varredura usar."""
    fonte = descobrir_fonte(loja)
    if (fonte["url_folhetos"] != loja.get("url_folhetos")
            or fonte["slug"] != (str(loja["slug"]) if loja.get("slug")
                                 else None)):
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE lojas SET url_folhetos=%s, slug=%s WHERE id=%s",
                (fonte["url_folhetos"], fonte["slug"], loja["id"]))
        conn.commit()
    loja.update(fonte)
    return fonte


# Página do agregador de encartes da cidade da loja (fonte alternativa).
def pagina_agregador_atacadao(loja):
    cidade = pedaco_endereco(loja.get("cidade") or "")
    if not cidade:
        raise RuntimeError(
            f"{loja.get('nome')}: sem cidade cadastrada para o agregador")
    return (f"https://www.portafolhetos.com.br/ofertas/{cidade}/atacadao/")
