#!/usr/bin/env python3
"""Varredura histórica: todos os folhetos de até 2 meses atrás.

Enumera cada folheto arquivado no agregador de encartes (Seus Folhetos)
para as redes das lojas cadastradas, baixa todas as páginas, guarda
arquivo e hash, lê o rodapé para provar a quais lojas o folheto vale e
só importa para as lojas dele quando o rodapé confirma: cidade da loja
na lista de lojas válidas, ou validade para todo o estado de São Paulo
sem a cidade nas exceções. Folheto de outra região entra no relatório
como não atribuível, nunca como preço da loja dele.

Preço importado segue a regra de sempre: só preço no app vira preço;
item sem preço no app entra marcado "sem preço no app", sem inventar.
A data guardada é o primeiro dia de validade do folheto.

Uso: python3 varredura_historica.py [--desde 2026-10-16] [--limite N]
Relatório completo em folhetos/historico-2-meses.json.
"""
# Papel no programa: recuperar os folhetos antigos verificáveis e
# importar o histórico sem atribuir folheto de outra região à loja.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import argparse
import datetime
import hashlib
import json
import os
import re
import urllib.request

import banco
import varredura

BASE = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(BASE, "folhetos", "historico")
RELATORIO = os.path.join(BASE, "folhetos", "historico-2-meses.json")
UA = {"User-Agent": "Mozilla/5.0"}

# Rede no arquivo do agregador -> lojas cadastradas candidatas e a
# palavra da cidade que precisa aparecer no rodapé de cada uma.
REDES = {
    "assai-atacadista": {
        "prefixo_pagina": "assai-atacadista-ofertas",
        "lojas": {"assai": "taboao",
                  "assai-atacadista-sao-mateus-sao-paulo": "sao mateus"},
    },
    "atacadao": {
        "prefixo_pagina": "atacadao-ofertas",
        "lojas": {"atacadao_regis": "taboao",
                  "atacadao_tesouro": "taboao"},
    },
    "carrefour": {
        "prefixo_pagina": "carrefour-hiper-ofertas",
        "lojas": {"carrefour-taboao-da-serra-taboao-da-serra": "taboao"},
    },
    "tenda-atacado": {
        "prefixo_pagina": "tenda-atacado-ofertas",
        "lojas": {"tenda-atacado-sao-mateus-sao-paulo": "sao mateus"},
    },
}


# Baixa página ou imagem do agregador.
def baixar(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


# Enumera todos os folhetos arquivados da rede nos meses do período.
def enumerar(rede, desde, ate):
    """Lista (id, inicio, fim, url) de cada folheto arquivado da rede
    que encosta no período, sem repetir folheto que cruza o mês."""
    achados = {}
    mes = datetime.date(desde.year, desde.month, 1)
    while mes <= ate:
        url = (f"https://ofertas.seusfolhetos.com.br/arquivo/{rede}/"
               f"{mes:%m-%Y}")
        try:
            html = baixar(url).decode("utf-8", "ignore")
        except Exception as exc:  # noqa: BLE001
            varredura.log(f"Arquivo {url} falhou: {exc}")
            html = ""
        # Cada cartão do arquivo traz link e validade no título dele.
        cartoes = re.findall(
            r'href="(https://[^"]*folheto-(\d+)-0)" '
            r'title="Folheto [^"]*?- (\d{2})/(\d{2})/(\d{4}) - '
            r'(\d{2})/(\d{2})/(\d{4})\."', html)
        for url_folheto, fid, d1, m1, a1, d2, m2, a2 in cartoes:
            inicio = datetime.date(int(a1), int(m1), int(d1))
            fim = datetime.date(int(a2), int(m2), int(d2))
            if fim >= desde and inicio <= ate:
                achados[fid] = {"id": fid, "inicio": inicio, "fim": fim,
                                "url": url_folheto}
        mes = (mes.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
    return [achados[k] for k in sorted(achados, key=int)]


# Descobre as páginas (imagens originais) de um folheto arquivado.
def paginas_do_folheto(rede, folheto):
    prefixo = REDES[rede]["prefixo_pagina"]
    imagens = []
    for numero in range(30):
        url = (f"https://ofertas.seusfolhetos.com.br/{prefixo}/"
               f"folheto-{folheto['id']}-{numero}")
        try:
            html = baixar(url).decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            break
        candidatas = [i for i in re.findall(r'https?://[^"\' ]+\.jpg', html)
                      if "-950-100000" in i]
        if not candidatas:
            break
        # Imagem original, sem redução: é a que o OCR lê melhor.
        imagens.append(re.sub(r"-\d+-100000\.jpg$", ".jpg", candidatas[0]))
        total = re.search(r"(\d+) / (\d+)", re.sub(r"<[^>]+>", " ", html))
        if total and int(total.group(1)) >= int(total.group(2)):
            break
    return imagens


# Baixa e guarda cada página com hash, registrando no banco.
def baixar_paginas(conn, rede, folheto, urls):
    os.makedirs(PASTA, exist_ok=True)
    caminhos = []
    for numero, url in enumerate(urls):
        nome = f"{rede}-{folheto['id']}-{numero + 1}.jpg"
        caminho = os.path.join(PASTA, nome)
        if not os.path.exists(caminho):
            with open(caminho, "wb") as f:
                f.write(baixar(url))
        with open(caminho, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        with conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS folhetos_registro ("
                "id SERIAL PRIMARY KEY, loja_id TEXT REFERENCES lojas(id), "
                "url TEXT, arquivo TEXT, sha256 TEXT, "
                "validade_inicio DATE, validade_fim DATE, "
                "baixado_em TIMESTAMPTZ NOT NULL DEFAULT now(), "
                "UNIQUE (arquivo, sha256))")
            cur.execute(
                "INSERT INTO folhetos_registro (url, arquivo, sha256, "
                "validade_inicio, validade_fim) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (url, "historico/" + nome, sha,
                 folheto["inicio"], folheto["fim"]))
        conn.commit()
        caminhos.append(caminho)
    return caminhos


# Lê o rodapé das páginas para provar a quais lojas o folheto vale.
def texto_rodape(caminhos):
    """Texto da faixa de baixo de cada página, onde fica a lista de
    lojas válidas e as exceções do folheto."""
    from PIL import Image
    textos = []
    for caminho in caminhos:
        imagem = Image.open(caminho).convert("RGB")
        largura, altura = imagem.size
        faixa = imagem.crop((0, int(altura * 0.74), largura, altura))
        faixa = faixa.resize((largura * 2, faixa.height * 2))
        temporario = caminho + ".rodape.jpg"
        faixa.save(temporario, "JPEG", quality=92)
        try:
            palavras, _ = varredura.ocr_palavras(temporario)
            textos.append(" ".join(p["texto"] for p in palavras))
        finally:
            os.remove(temporario)
    return varredura.normalizar(" ".join(textos))


# Decide, pelo rodapé, quais lojas cadastradas o folheto atende.
def lojas_atendidas(rede, rodape):
    """Loja entra só com prova no rodapé: cidade dela na lista de lojas
    válidas, ou validade para todo o estado de SP sem ela nas exceções.
    O OCR cola as palavras do rodapé, então a comparação tira os espaços."""
    # O OCR do rodapé troca letras por números parecidos (0 por o,
    # 3 por j, 1 por i): desfaz a troca antes de comparar.
    compacto = (rodape.replace(" ", "").replace("0", "o")
                .replace("3", "j").replace("1", "i"))
    atendidas = []
    estadual = ("todasaslojasdoestadodesaopaulo" in compacto
                or "lojasdoestadodesaopaulo" in compacto
                or "estadodesaopaulo" in compacto)
    for loja_id, cidade in REDES[rede]["lojas"].items():
        cidade_compacta = cidade.replace(" ", "")
        if cidade_compacta in compacto:
            # Cidade citada depois de "exceto" é exceção, não validade.
            trecho = (compacto[compacto.rfind("exceto"):]
                      if "exceto" in compacto else "")
            if cidade_compacta not in trecho:
                atendidas.append(loja_id)
        elif estadual:
            atendidas.append(loja_id)
    return atendidas


# Importa os itens do folheto para as lojas provadas, na data dele.
def importar(conn, rede, folheto, caminhos, loja_ids):
    origem = f"historico-folheto-{rede}-{folheto['id']}"
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM varreduras WHERE origem=%s", (origem,))
        linha = cur.fetchone()
        if linha:
            return {"ja_importado": True, "itens": 0, "precos_app": 0}
        cur.execute(
            "INSERT INTO varreduras (origem, status, publicada, "
            "total_produtos, detalhes, iniciada_em, terminada_em) VALUES "
            "(%s,'concluida',true,0,%s,%s,now()) RETURNING id",
            (origem,
             json.dumps({"fonte": folheto["url"],
                         "validade": f"{folheto['inicio']} a {folheto['fim']}",
                         "lojas": loja_ids}),
             folheto["inicio"]))
        varredura_id = cur.fetchone()[0]
    itens_total = 0
    precos_app = 0
    for loja_id in loja_ids:
        encontrados = varredura.coletar_loja(
            caminhos, loja_id,
            f"até {folheto['fim']:%d/%m/%Y}", folheto["url"])
        for item in encontrados.values():
            preco = item["precos"][loja_id]
            pid = banco.produto_id(conn, item["nome"], item["area"],
                                   item["categoria"], None,
                                   folheto["inicio"])
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO ofertas (varredura_id, produto_id, "
                    "loja_id, data, preco_app, sem_preco_app, unidade, "
                    "validade_texto, validade_inicio, validade_fim, nota, "
                    "fonte_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (varredura_id, produto_id, loja_id) "
                    "DO NOTHING",
                    (varredura_id, pid, loja_id, folheto["inicio"],
                     preco.get("preco"), bool(preco.get("sem_preco_app")),
                     preco.get("unidade"), item.get("validade"),
                     folheto["inicio"], folheto["fim"],
                     "folheto antigo recuperado do arquivo de encartes; "
                     "rodapé conferido para esta loja",
                     folheto["url"]))
                itens_total += cur.rowcount
                if preco.get("preco") is not None:
                    precos_app += cur.rowcount
    with conn.cursor() as cur:
        cur.execute("UPDATE varreduras SET total_produtos=%s WHERE id=%s",
                    (itens_total, varredura_id))
    conn.commit()
    return {"ja_importado": False, "itens": itens_total,
            "precos_app": precos_app}


# Roda a varredura histórica completa e grava o relatório enumerado.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desde", default="2026-10-16")
    parser.add_argument("--ate", default=str(datetime.date.today()))
    parser.add_argument("--limite", type=int, default=0,
                        help="máximo de folhetos por rede (teste)")
    args = parser.parse_args()
    desde = datetime.date.fromisoformat(args.desde)
    ate = datetime.date.fromisoformat(args.ate)
    conn = banco.conectar()
    banco.garantir_schema(conn)
    relatorio = {"desde": str(desde), "ate": str(ate), "redes": {}}
    for rede in REDES:
        folhetos = enumerar(rede, desde, ate)
        if args.limite:
            folhetos = folhetos[:args.limite]
        varredura.log(f"Histórico {rede}: {len(folhetos)} folhetos "
                      f"arquivados no período")
        entradas = []
        for folheto in folhetos:
            entrada = {"id": folheto["id"],
                       "inicio": str(folheto["inicio"]),
                       "fim": str(folheto["fim"]),
                       "url": folheto["url"]}
            try:
                urls = paginas_do_folheto(rede, folheto)
                entrada["paginas"] = len(urls)
                if not urls:
                    entrada["resultado"] = "sem páginas legíveis no arquivo"
                    entradas.append(entrada)
                    continue
                caminhos = baixar_paginas(conn, rede, folheto, urls)
                rodape = texto_rodape(caminhos)
                entrada["rodape"] = rodape[:600]
                loja_ids = lojas_atendidas(rede, rodape)
                entrada["lojas"] = loja_ids
                if not loja_ids:
                    entrada["resultado"] = (
                        "não atribuível às lojas cadastradas pelo rodapé")
                else:
                    resultado = importar(conn, rede, folheto, caminhos,
                                         loja_ids)
                    entrada.update(resultado)
                    entrada["resultado"] = (
                        "já importado antes" if resultado["ja_importado"]
                        else "importado")
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                entrada["resultado"] = f"falhou: {exc}"
            varredura.log(f"Histórico {rede} {folheto['id']} "
                          f"{folheto['inicio']} a {folheto['fim']}: "
                          f"{entrada['resultado']} "
                          f"lojas={entrada.get('lojas')} "
                          f"itens={entrada.get('itens')}")
            entradas.append(entrada)
            relatorio["redes"][rede] = entradas
            with open(RELATORIO, "w", encoding="utf-8") as f:
                json.dump(relatorio, f, ensure_ascii=False, indent=1)
    # Página e CSV regenerados com o histórico novo, sem trocar o atual.
    varredura.regenerar_dados_json(conn)
    varredura.exportar_csv(conn)
    conn.close()
    print(json.dumps({rede: len(e) for rede, e in
                      relatorio["redes"].items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
