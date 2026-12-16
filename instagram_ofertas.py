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
def extrair_itens(texto):  # extrai produto e preço legível do texto do post
    itens = []  # itens achados no texto do post
    nome_anterior = None  # nome do produto na linha anterior, quando o preço vem na linha de baixo
    for linha in texto.splitlines():  # passa por cada linha do texto do post
        achados = list(PADRAO_PRECO.finditer(linha))  # preços legíveis nesta linha
        if not achados:  # linha sem preço pode ser o nome do produto
            candidato = limpar_nome(linha)  # nome candidato desta linha sem preço
            if candidato:  # linha serve como nome do próximo preço
                nome_anterior = candidato  # guarda o nome para a linha do preço
            continue  # pula para a próxima linha do post
        for achado in achados:  # passa por cada preço legível da linha
            valor = float(achado.group(1).replace(".", "").replace(",", "."))  # valor do preço como número
            if valor <= 0 or valor > 10000:  # preço fora do razoável não entra
                continue  # pula o preço fora do razoável
            nome = limpar_nome(linha[:achado.start()])  # nome escrito antes do preço na mesma linha
            if not nome or re.fullmatch(r"(?:[\d\s.,]|uni\.?|unidades?|por|kg|litros?|l)+", nome, re.IGNORECASE):  # linha só com quantidade e preço usa o nome da linha anterior
                nome = nome_anterior  # nome do produto vem da linha anterior
            if not nome:  # preço sem produto legível não gera item
                continue  # pula o preço sem produto
            unidade = (achado.group(2) or "un").lower().lstrip("/")  # unidade do preço, padrão unidade
            itens.append({"nome": nome, "preco": valor, "unidade": unidade})  # guarda o item legível do post
    return itens  # devolve os itens legíveis do post


# Converte os posts de uma loja em itens no formato da varredura.
def coletar_instagram(loja_id, posts, perfil=""):  # converte posts recentes em itens, com o perfil do cadastro
    """posts: lista de dicts com legenda/texto_na_tela/texto_ocr, url e
    data (ISO ou 'AAAA-MM-DD HH:MM:SS'). Retorna dict por produto, no
    mesmo formato de coletar_loja: nome, area, categoria, nota, fonte_url
    e precos{loja_id: {preco, unidade}}."""
    perfil = perfil or PERFIS.get(loja_id, "")  # perfil do cadastro, ou o conhecido do catálogo como reserva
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
        for item in extrair_itens(texto):  # passa por cada item legível deste post
            chave = item["nome"].lower()  # chave do produto pelo nome em minúsculas
            anterior = encontrados.get(chave)  # item já achado com este nome, quando existe
            if anterior and anterior["precos"][loja_id]["preco"] <= item["preco"]:  # mesmo produto com preço menor já guardado
                continue  # fica o menor preço legível do mesmo produto
            encontrados[chave] = {  # guarda o item legível do post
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


# Perfil do Instagram salvo no cadastro da loja (nunca fixo no código).
def perfil_da_loja(loja):  # descobre o perfil do Instagram pelo cadastro da loja
    for campo in ("slug", "url_folhetos", "fonte_url"):  # olha os campos do cadastro que podem guardar o perfil
        valor = str(loja.get(campo) or "").strip()  # valor guardado neste campo do cadastro
        achado = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", valor)  # procura o perfil dentro do endereço salvo
        if achado:  # o endereço salvo traz o perfil da loja
            return achado.group(1)  # devolve o perfil achado no cadastro
        if campo == "slug" and re.fullmatch(r"@?[A-Za-z0-9_.]{2,30}", valor) and loja.get("fonte_instagram"):  # slug guardado como perfil, marcado como Instagram
            return valor.lstrip("@")  # devolve o perfil sem o sinal de arroba
    return PERFIS.get(loja.get("id"), "")  # reserva: perfil conhecido das lojas de Instagram do catálogo


# Posts públicos recentes do perfil, quando o Instagram deixa ler sem login.
def buscar_posts_publicos(perfil):  # tenta ler os posts públicos recentes do perfil
    import urllib.request  # biblioteca para baixar a página pública do perfil
    endereco = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={perfil}"  # endereço público de informações do perfil
    pedido = urllib.request.Request(endereco, headers={"User-Agent": "Mozilla/5.0", "x-ig-app-id": "936619743392459"})  # pedido identificado como navegador comum
    with urllib.request.urlopen(pedido, timeout=30) as resposta:  # baixa a resposta pública do Instagram
        dados = json.loads(resposta.read())  # transforma a resposta em dados legíveis
    usuario = (dados.get("data") or {}).get("user") or {}  # dados do perfil dentro da resposta
    posts = []  # lista de posts recentes encontrados
    for aresta in ((usuario.get("edge_owner_to_timeline_media") or {}).get("edges") or []):  # passa pelos posts recentes do perfil
        no = aresta.get("node") or {}  # dados de um post recente
        legendas = ((no.get("edge_media_to_caption") or {}).get("edges") or [{}])  # legenda escrita do post, quando existe
        legenda = ((legendas[0].get("node") or {}).get("text") or "") if legendas else ""  # texto da legenda do post
        posts.append({"legenda": legenda, "url": f"https://www.instagram.com/p/{no.get('shortcode')}/", "data": datetime.datetime.fromtimestamp(no.get("taken_at_timestamp") or 0).date().isoformat(), "imagem_url": no.get("display_url")})  # guarda legenda, endereço, data e imagem do post
    return posts  # devolve os posts públicos recentes do perfil


# Coleta da loja de Instagram na varredura do dia, sem inventar preço.
def coletar_loja_instagram(loja, pasta_folhetos, hoje=None):  # coleta as ofertas recentes do Instagram desta loja
    perfil = perfil_da_loja(loja)  # perfil do Instagram salvo no cadastro da loja
    if not perfil:  # loja sem perfil de Instagram no cadastro
        raise RuntimeError("loja sem perfil de Instagram cadastrado")  # erro honesto, sem inventar fonte
    hoje = hoje or datetime.date.today()  # dia de hoje, para só aceitar post recente
    arquivo_posts = f"{pasta_folhetos}/instagram-{loja['id']}.json"  # arquivo de posts recentes lidos pelo agente, quando existe
    posts = []  # posts recentes que serão lidos nesta coleta
    fonte_posts = "instagram público"  # de onde os posts vieram, para registrar na fonte
    try:  # tenta primeiro o arquivo de posts recentes já lidos
        with open(arquivo_posts, encoding="utf-8") as arquivo:  # abre o arquivo de posts recentes da loja
            posts = json.load(arquivo)  # lê a lista de posts recentes guardada
        fonte_posts = "posts recentes lidos pelo agente"  # registra que os posts vieram da leitura do agente
    except (OSError, ValueError):  # sem arquivo de posts, tenta a leitura pública
        posts = buscar_posts_publicos(perfil)  # tenta ler os posts públicos do perfil
    recentes = []  # posts recentes o bastante para ser oferta de hoje
    for post in posts:  # passa por cada post encontrado
        data_texto = str(post.get("data") or post.get("created_at") or "")[:10]  # data do post, só o dia
        try:  # confere se a data do post é legível
            data_post = datetime.date.fromisoformat(data_texto)  # data do post como data de verdade
        except ValueError:  # post sem data legível não entra como oferta de hoje
            continue  # pula o post sem data legível
        if 0 <= (hoje - data_post).days <= 7:  # post da última semana pode ser oferta vigente
            recentes.append(post)  # guarda o post recente para leitura
    if not recentes:  # nenhum post recente para ler
        raise RuntimeError(f"Instagram @{perfil}: nenhum post recente legível hoje; nada foi inventado")  # erro honesto, sem inventar preço
    encontrados = coletar_instagram(loja["id"], recentes, perfil)  # extrai produto e preço legível dos posts recentes
    return encontrados, [{"fonte": f"Instagram @{perfil} ({fonte_posts})", "posts_recentes": len(recentes), "itens": len(encontrados)}]  # devolve itens e a fonte registrada
