#!/usr/bin/env python3  # programa da carga histórica única, rodado fora da varredura do dia
"""Carga histórica única: folhetos dos últimos 2 meses, fora da varredura comum.  # explicação geral do programa
A varredura comum lê só folhetos válidos do dia; esta carga roda uma vez  # separação entre dia e histórico
para popular o banco e o histórico, e rodar de novo não duplica nada:  # idempotência da carga
folheto já conferido é pulado pelo registro de decisão guardado, sem  # pré-filtro pela decisão guardada
baixar nem ler de novo; folheto novo passa por pré-filtro barato (só a  # pré-filtro barato antes da leitura completa
faixa do rodapé das primeiras e últimas páginas) e só é lido inteiro  # rodapé prova a quais lojas o folheto vale
quando o rodapé prova que vale para uma loja cadastrada.  # só importa com prova do rodapé
"""  # fim da explicação geral do programa
# Papel no programa: popular o histórico com folhetos antigos verificáveis, uma vez só.  # papel deste arquivo no programa
# Comentários em português em toda linha, para estudo depois.  # regra de comentários deste arquivo
import argparse  # lê as opções da linha de comando da carga histórica
import concurrent.futures  # confere vários folhetos antigos em paralelo controlado
import datetime  # datas de validade dos folhetos antigos
import hashlib  # resumo do conteúdo de cada página baixada
import json  # relatório da carga em formato legível por programa
import os  # caminhos de pastas e arquivos no servidor
import re  # procura padrões de texto nas páginas do arquivo de encartes
import time  # mede o tempo total da carga histórica
import urllib.request  # baixa páginas e imagens do arquivo de encartes
import banco  # banco de dados do comparador, onde o histórico é gravado
import varredura  # leitura de folheto já existente, reaproveitada aqui
BASE = os.path.dirname(os.path.abspath(__file__))  # pasta onde este programa fica no servidor
PASTA = os.path.join(BASE, "folhetos", "historico")  # pasta dos folhetos antigos baixados
RELATORIO = os.path.join(BASE, "folhetos", "historico-2-meses.json")  # relatório enumerado da carga histórica
UA = {"User-Agent": "Mozilla/5.0"}  # identificação de navegador comum para baixar
REDES_ARQUIVO = {  # redes do arquivo de encartes e o prefixo de página de cada uma
    "assai-atacadista": ("assai", "assai-atacadista-ofertas"),  # Assaí no arquivo de encartes
    "atacadao": ("atacadao", "atacadao-ofertas"),  # Atacadão no arquivo de encartes
    "carrefour": ("carrefour", "carrefour-hiper-ofertas"),  # Carrefour no arquivo de encartes
    "tenda-atacado": ("tenda", "tenda-atacado-ofertas"),  # Tenda no arquivo de encartes
}  # fim das redes do arquivo de encartes
SUPLEMENTO_SP = [  # folhetos de São Paulo do outro agregador, conferidos pelo mesmo rodapé
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-sp-de-quinta-feira-22-10-2026-472782/"),  # suplemento Assaí de outubro
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-de-segunda-feira-16-11-2026-482877/"),  # suplemento Assaí de novembro
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-esquenta-black-de-segunda-feira-16-11-2026-482929/"),  # suplemento Assaí esquenta black
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-black-friday-de-quinta-feira-19-11-2026-483995/"),  # suplemento Assaí black friday
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-sp-de-segunda-feira-23-11-2026-483994/"),  # suplemento Assaí fim de novembro
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-black-friday-de-quarta-feira-25-11-2026-484730/"),  # suplemento Assaí black friday dois
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-de-domingo-29-11-2026-485403/"),  # suplemento Assaí domingo novembro
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-de-domingo-29-11-2026-485405/"),  # suplemento Assaí domingo novembro dois
    ("assai-atacadista", "https://www.portafolhetos.com.br/assai-atacadista/assai-atacadista-ofertas-sp-de-terca-feira-08-12-2026-486749/"),  # suplemento Assaí dezembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-quinta-feira-29-10-2026-476990/"),  # suplemento Atacadão outubro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-sabado-31-10-2026-478950/"),  # suplemento Atacadão fim de outubro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-segunda-feira-16-11-2026-482874/"),  # suplemento Atacadão novembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-black-november-de-segunda-feira-16-11-2026-482878/"),  # suplemento Atacadão black november
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-terca-feira-17-11-2026-483160/"),  # suplemento Atacadão meio de novembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-sabado-28-11-2026-485258/"),  # suplemento Atacadão fim de novembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-da-semana-de-segunda-feira-30-11-2026-485532/"),  # suplemento Atacadão semana novembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-terca-feira-01-12-2026-485625/"),  # suplemento Atacadão dezembro
    ("atacadao", "https://www.portafolhetos.com.br/atacadao/atacadao-ofertas-sp-de-terca-feira-08-12-2026-486679/"),  # suplemento Atacadão dezembro dois
]  # fim dos folhetos do suplemento de São Paulo
def baixar(url):  # baixa página ou imagem do arquivo de encartes
    pedido = urllib.request.Request(url, headers=UA)  # pedido identificado como navegador comum
    with urllib.request.urlopen(pedido, timeout=20) as resposta:  # baixa o conteúdo pedido, sem travar a carga num site lento
        return resposta.read()  # devolve o conteúdo baixado
def lojas_candidatas(conn):  # lojas cadastradas que podem receber folheto antigo, por rede do arquivo
    candidatas = {rede: {} for rede in REDES_ARQUIVO}  # mapa de rede do arquivo para lojas candidatas
    with conn.cursor() as cur:  # abre o cursor da busca de lojas cadastradas
        cur.execute("SELECT id, rede, cidade, bairro FROM lojas WHERE ativa")  # busca as lojas ativas do cadastro
        linhas = cur.fetchall()  # lojas ativas encontradas no cadastro
    for loja_id, rede, cidade, bairro in linhas:  # passa por cada loja ativa cadastrada
        rede_norm = varredura.normalizar(rede or "")  # rede da loja padronizada para comparar
        palavras = []  # palavras que provam esta loja no rodapé do folheto
        cidade_norm = varredura.normalizar(cidade or "")  # cidade da loja padronizada
        primeira = cidade_norm.split()[0] if cidade_norm.split() else ""  # primeira palavra da cidade da loja
        if len(primeira) > 3 and primeira != "sao":  # primeira palavra forte da cidade, como taboao
            palavras.append(primeira)  # guarda a palavra da cidade como prova
        bairro_compacto = varredura.normalizar(bairro or "").replace(" ", "")  # bairro da loja sem espaços, como saomateus
        if len(bairro_compacto) > 5:  # bairro com nome forte o bastante para provar
            palavras.append(bairro_compacto)  # guarda o bairro como prova da loja
        palavras_bairro = varredura.normalizar(bairro or "").split()  # palavras do bairro da loja, separadas
        if len(palavras_bairro) >= 2:  # bairro com duas palavras ou mais, como cidade sao mateus
            palavras.append("".join(palavras_bairro[-2:]))  # guarda as duas últimas palavras juntas, como saomateus
        if "saomateus" in varredura.normalizar(cidade or "").replace(" ", "") or "saomateus" in bairro_compacto:  # loja de São Mateus citada pelo bairro
            palavras.append("saomateus")  # São Mateus também prova a loja
        for rede_arquivo, (trecho_rede, _prefixo) in REDES_ARQUIVO.items():  # passa pelas redes do arquivo de encartes
            if trecho_rede in rede_norm and palavras:  # loja desta rede com palavra de prova
                candidatas[rede_arquivo][loja_id] = palavras  # loja entra como candidata desta rede
    return candidatas  # devolve as lojas candidatas por rede do arquivo
def enumerar(rede, desde, ate):  # enumera os folhetos arquivados da rede no período pedido
    achados = {}  # folhetos achados no arquivo, pelo identificador
    mes = datetime.date(desde.year, desde.month, 1)  # primeiro mês do período da carga
    while mes <= ate:  # passa por cada mês do período da carga
        url = f"https://ofertas.seusfolhetos.com.br/arquivo/{rede}/{mes:%m-%Y}"  # página do arquivo deste mês e rede
        try:  # tenta baixar a página do arquivo deste mês
            html = baixar(url).decode("utf-8", "ignore")  # conteúdo da página do arquivo
        except Exception as exc:  # página do arquivo falhou neste mês
            varredura.log(f"Carga histórica: arquivo {url} falhou: {exc}")  # registra a falha do arquivo
            html = ""  # sem página, nenhum folheto deste mês
        cartoes = re.findall(r'href="(https://[^"]*folheto-(\d+)-0)" title="Folheto [^"]*?- (\d{2})/(\d{2})/(\d{4}) - (\d{2})/(\d{2})/(\d{4})\."', html)  # cartões de folheto com validade na página
        for url_folheto, fid, d1, m1, a1, d2, m2, a2 in cartoes:  # passa por cada folheto arquivado do mês
            inicio = datetime.date(int(a1), int(m1), int(d1))  # primeiro dia de validade do folheto
            fim = datetime.date(int(a2), int(m2), int(d2))  # último dia de validade do folheto
            if fim >= desde and inicio <= ate:  # folheto encosta no período da carga
                achados[fid] = {"id": fid, "inicio": inicio, "fim": fim, "url": url_folheto}  # guarda o folheto enumerado
        mes = (mes.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)  # avança para o próximo mês do período
    return [achados[k] for k in sorted(achados, key=int)]  # devolve os folhetos enumerados em ordem
def paginas_do_folheto(rede, folheto):  # descobre os endereços das páginas de um folheto arquivado
    prefixo = REDES_ARQUIVO[rede][1]  # prefixo de página desta rede no arquivo
    imagens = []  # endereços das páginas do folheto, em ordem
    for numero in range(30):  # passa pelas páginas possíveis do folheto
        url = f"https://ofertas.seusfolhetos.com.br/{prefixo}/folheto-{folheto['id']}-{numero}"  # página do folheto no arquivo
        try:  # tenta baixar a página do folheto no arquivo
            html = baixar(url).decode("utf-8", "ignore")  # conteúdo da página do folheto
        except Exception:  # página não existe, o folheto acabou
            break  # para de procurar páginas deste folheto
        candidatas = [i for i in re.findall(r'https?://[^\s\'"]+\.jpg', html) if "-950-100000" in i]  # imagens grandes da página do folheto
        if not candidatas:  # página sem imagem grande legível
            break  # para de procurar páginas deste folheto
        imagens.append(re.sub(r"-\d+-100000\.jpg$", ".jpg", candidatas[0]))  # imagem original da página, que a leitura lê melhor
        total = re.search(r"(\d+) / (\d+)", re.sub(r"<[^>]+>", " ", html))  # contador de páginas mostrado no arquivo
        if total and int(total.group(1)) >= int(total.group(2)):  # chegou na última página do folheto
            break  # para na última página do folheto
    return imagens  # devolve os endereços das páginas do folheto
def baixar_pagina(rede, folheto, numero, url):  # baixa uma página do folheto antigo, reaproveitando arquivo existente
    os.makedirs(PASTA, exist_ok=True)  # garante a pasta dos folhetos antigos
    nome = f"{rede}-{folheto['id']}-{numero + 1}.jpg"  # nome do arquivo desta página no servidor
    caminho = os.path.join(PASTA, nome)  # caminho completo do arquivo desta página
    if not (os.path.exists(caminho) and os.path.getsize(caminho) > 10000):  # página ainda não baixada
        with open(caminho, "wb") as arquivo:  # abre o arquivo para guardar a página
            arquivo.write(baixar(url))  # grava a página baixada no servidor
    return caminho  # devolve o caminho da página guardada
def registrar_paginas(conn, rede, folheto, urls, caminhos):  # registra as páginas baixadas em lote, uma conexão só
    registros = []  # registros das páginas para gravar em lote
    for url, caminho in zip(urls, caminhos):  # passa por cada página baixada do folheto
        with open(caminho, "rb") as arquivo:  # abre a página guardada para resumir
            resumo = hashlib.sha256(arquivo.read()).hexdigest()  # resumo do conteúdo da página
        registros.append((url, "historico/" + os.path.basename(caminho), resumo, folheto["inicio"], folheto["fim"]))  # monta o registro desta página
    with conn.cursor() as cur:  # abre o cursor do registro em lote
        import psycopg2.extras  # biblioteca de gravação em lote do banco
        psycopg2.extras.execute_values(cur, "INSERT INTO folhetos_registro (url, arquivo, sha256, validade_inicio, validade_fim) VALUES %s ON CONFLICT DO NOTHING", registros)  # registra todas as páginas numa consulta só
    conn.commit()  # confirma os registros de uma vez só
def texto_rodape(caminhos):  # lê só a faixa do rodapé das páginas, pré-filtro barato antes da leitura completa
    from PIL import Image  # biblioteca de imagem, para recortar a faixa do rodapé
    textos = []  # textos lidos dos rodapés das páginas escolhidas
    escolhidas = list(dict.fromkeys(caminhos))  # todas as páginas distintas, prova pode estar em página interna
    for caminho in escolhidas:  # passa por cada página escolhida do rodapé
        imagem = Image.open(caminho).convert("RGB")  # abre a página do folheto como imagem
        largura, altura = imagem.size  # tamanho da página do folheto
        faixa = imagem.crop((0, int(altura * 0.74), largura, altura))  # recorta só a faixa de baixo, onde fica o rodapé
        if faixa.width > 1200:  # faixa gigante é reduzida para a leitura ser rápida
            faixa = faixa.resize((1200, int(faixa.height * 1200 / faixa.width)))  # reduz a faixa mantendo a proporção
        temporario = caminho + f".rodape-{os.getpid()}-{id(caminho)}.jpg"  # arquivo temporário da faixa recortada
        faixa.save(temporario, "JPEG", quality=90)  # grava a faixa recortada para leitura
        try:  # lê a faixa do rodapé com o mesmo leitor dos folhetos
            palavras, _tamanho = varredura.ocr_palavras(temporario)  # palavras lidas da faixa do rodapé
            textos.append(" ".join(p["texto"] for p in palavras))  # junta o texto lido deste rodapé
        finally:  # apaga a faixa temporária aconteça o que acontecer
            os.remove(temporario)  # apaga o arquivo temporário da faixa
    return varredura.normalizar(" ".join(textos))  # devolve o rodapé padronizado para comparar
def lojas_atendidas(candidatas_rede, rodape):  # decide pelo rodapé quais lojas cadastradas o folheto atende
    compacto = rodape.replace(" ", "").replace("0", "o").replace("3", "j").replace("1", "i")  # rodapé sem espaços e com trocas de leitura desfeitas
    estadual = bool(re.search(r"doestadode(saopaulo|sopaulo|saopao|saopado|saopauo|sopao)", compacto)) or ("estadode" in compacto and "paulo" in compacto)  # validade para todo o estado de São Paulo no rodapé
    atendidas = []  # lojas provadas pelo rodapé deste folheto
    for loja_id, palavras in candidatas_rede.items():  # passa por cada loja candidata desta rede
        provada = False  # esta loja ainda não foi provada pelo rodapé
        for palavra in palavras:  # passa pelas palavras de prova desta loja
            if palavra in compacto:  # palavra da loja aparece no rodapé
                trecho_excecao = compacto[compacto.rfind("exceto"):] if "exceto" in compacto else ""  # trecho depois de exceto, que é exceção e não validade
                if palavra not in trecho_excecao:  # loja citada fora das exceções do rodapé
                    provada = True  # loja provada pelo rodapé do folheto
            elif estadual:  # folheto vale para todo o estado de São Paulo
                provada = True  # loja do estado entra pela validade estadual
        if provada:  # loja provada por cidade, bairro ou validade estadual
            atendidas.append(loja_id)  # guarda a loja atendida por este folheto
    return atendidas  # devolve as lojas provadas pelo rodapé
def decisao_guardada(conn, rede, folheto_id):  # decisão já guardada deste folheto, para pular sem baixar nem ler
    with conn.cursor() as cur:  # abre o cursor da procura da decisão guardada
        cur.execute("SELECT resultado, lojas, itens FROM carga_historica_registro WHERE rede=%s AND folheto_id=%s", (rede, str(folheto_id)))  # procura a decisão guardada deste folheto
        linha = cur.fetchone()  # decisão guardada encontrada, quando existe
    if not linha or linha[0].startswith("falhou"):  # sem decisão, ou falha antiga que merece nova tentativa
        return None  # folheto precisa ser conferido de verdade
    return {"resultado": linha[0], "lojas": linha[1], "itens": linha[2], "pulado": True}  # devolve a decisão guardada, marcada como pulada
def guardar_decisao(conn, rede, folheto_id, resultado, lojas, itens):  # guarda a decisão deste folheto para a próxima rodada pular
    with conn.cursor() as cur:  # abre o cursor para guardar a decisão
        import psycopg2.extras  # biblioteca de gravação de dados estruturados no banco
        cur.execute("INSERT INTO carga_historica_registro (rede, folheto_id, resultado, lojas, itens) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (rede, folheto_id) DO UPDATE SET resultado=EXCLUDED.resultado, lojas=EXCLUDED.lojas, itens=EXCLUDED.itens, conferido_em=now()", (rede, str(folheto_id), resultado, psycopg2.extras.Json(lojas), itens))  # guarda ou atualiza a decisão deste folheto
    conn.commit()  # confirma a decisão guardada
def importar(conn, rede, folheto, caminhos, loja_ids):  # importa os itens do folheto para as lojas provadas, na data dele
    origem = f"historico-folheto-{rede}-{folheto['id']}"  # origem única deste folheto antigo no banco
    produtos = {}  # produtos do folheto juntando as lojas provadas
    for loja_id in loja_ids:  # passa por cada loja provada pelo rodapé
        encontrados = varredura.coletar_loja(caminhos, loja_id, f"até {folheto['fim']:%d/%m/%Y}", folheto["url"])  # lê as páginas com leitura guardada, sem reler página conhecida
        for chave, item in encontrados.items():  # passa pelos itens achados para esta loja
            item["validade_inicio"] = folheto["inicio"]  # primeiro dia de validade do folheto antigo
            item["validade_fim"] = folheto["fim"]  # último dia de validade do folheto antigo
            item["nota"] = "folheto antigo recuperado do arquivo de encartes; rodapé conferido para esta loja"  # observação da origem antiga do preço
            if chave in produtos:  # produto já achado para outra loja provada
                produtos[chave]["precos"].update(item["precos"])  # junta o preço desta loja no mesmo produto
            else:  # produto novo neste folheto antigo
                produtos[chave] = item  # guarda o produto com o preço desta loja
    lista = list(produtos.values())  # lista final de produtos do folheto antigo
    for item in lista:  # passa por cada produto para limpar campos internos
        item.pop("_pagina", None)  # tira a página interna, que não vai para o banco
        item.pop("_caixa", None)  # tira a caixa interna, que não vai para o banco
    banco.gravar_varredura(conn, lista, origem, {"fonte": folheto["url"], "validade": f"{folheto['inicio']} a {folheto['fim']}", "lojas": loja_ids}, True, data=folheto["inicio"])  # grava em lote na data do folheto, sem duplicar se rodar de novo
    precos_app = sum(1 for item in lista for preco in item["precos"].values() if preco and preco.get("preco") is not None)  # quantos preços no app entraram deste folheto
    return {"itens": len(lista), "precos_app": precos_app}  # devolve quantos itens e preços entraram
def conferir_folheto(rede, folheto, candidatas_rede, urls_prontas=None):  # confere um folheto antigo com pré-filtro, importando só com prova do rodapé
    conn = banco.conectar()  # conexão própria deste fio de conferência
    try:  # garante fechar a conexão no fim, mesmo com erro
        guardada = decisao_guardada(conn, rede, folheto["id"])  # decisão guardada, tabelas já garantidas no começo da carga  # decisão guardada deste folheto, quando existe
        if guardada:  # folheto já conferido antes, pula sem baixar nem ler
            return {"id": str(folheto["id"]), "inicio": str(folheto["inicio"]), "fim": str(folheto["fim"]), "url": folheto["url"], **guardada}  # devolve a decisão guardada como resultado
        urls = urls_prontas if urls_prontas is not None else paginas_do_folheto(rede, folheto)  # endereços das páginas do folheto
        if not urls:  # folheto sem página legível no arquivo
            guardar_decisao(conn, rede, folheto["id"], "sem páginas legíveis no arquivo", [], 0)  # guarda a decisão de folheto sem página
            return {"id": str(folheto["id"]), "inicio": str(folheto["inicio"]), "fim": str(folheto["fim"]), "url": folheto["url"], "resultado": "sem páginas legíveis no arquivo", "lojas": [], "itens": 0}  # devolve o resultado sem página legível
        numeros_rodape = list(range(len(urls)))  # rodapé de todas as páginas distintas, sem repetir página
        caminhos_rodape = [baixar_pagina(rede, folheto, numero, urls[numero]) for numero in numeros_rodape]  # baixa só as páginas do rodapé primeiro
        rodape = texto_rodape(caminhos_rodape)  # lê só a faixa do rodapé, pré-filtro barato
        loja_ids = lojas_atendidas(candidatas_rede, rodape)  # lojas provadas pelo rodapé deste folheto
        if not loja_ids:  # rodapé não prova nenhuma loja cadastrada
            guardar_decisao(conn, rede, folheto["id"], "não atribuível às lojas cadastradas pelo rodapé", [], 0)  # guarda a decisão de não atribuível
            return {"id": str(folheto["id"]), "inicio": str(folheto["inicio"]), "fim": str(folheto["fim"]), "url": folheto["url"], "resultado": "não atribuível às lojas cadastradas pelo rodapé", "lojas": [], "itens": 0, "rodape": rodape[:600]}  # devolve o resultado não atribuível com o rodapé lido
        caminhos = [baixar_pagina(rede, folheto, numero, url) for numero, url in enumerate(urls)]  # baixa todas as páginas só do folheto provado
        registrar_paginas(conn, rede, folheto, urls, caminhos)  # registra as páginas do folheto provado em lote
        resultado = importar(conn, rede, folheto, caminhos, loja_ids)  # importa os itens para as lojas provadas
        guardar_decisao(conn, rede, folheto["id"], "importado", loja_ids, resultado["itens"])  # guarda a decisão de importado
        return {"id": str(folheto["id"]), "inicio": str(folheto["inicio"]), "fim": str(folheto["fim"]), "url": folheto["url"], "resultado": "importado", "lojas": loja_ids, **resultado, "rodape": rodape[:600]}  # devolve o resultado importado com contagens
    except Exception as exc:  # conferência deste folheto falhou
        conn.rollback()  # desfaz a transação incompleta deste folheto
        try:  # tenta guardar a falha para relatório, sem travar a carga
            guardar_decisao(conn, rede, folheto["id"], f"falhou: {exc}", [], 0)  # guarda a falha deste folheto
        except Exception:  # guardar a falha também falhou
            conn.rollback()  # desfaz a tentativa de guardar a falha
        return {"id": str(folheto["id"]), "inicio": str(folheto["inicio"]), "fim": str(folheto["fim"]), "url": folheto["url"], "resultado": f"falhou: {exc}", "lojas": [], "itens": 0}  # devolve a falha honesta deste folheto
    finally:  # fecha a conexão aconteça o que acontecer
        conn.close()  # fecha a conexão própria deste fio
def folhetos_suplemento(pulados=None):  # monta os folhetos do suplemento, pulando os já decididos sem baixar nada
    folhetos = []  # folhetos do suplemento prontos para conferência
    def montar_um(rede_url):  # monta um folheto do suplemento, para rodar em paralelo
        rede, url = rede_url  # rede e endereço deste folheto do suplemento
        fid = re.search(r"-(\d+)/?$", url).group(1)  # identificador do folheto no outro agregador
        folheto = {"id": "portafolhetos-" + fid, "url": url}  # folheto do suplemento com identificador próprio
        if pulados and folheto["id"] in pulados:  # suplemento já decidido antes, pula sem baixar página nenhuma
            folheto["pulado"] = pulados[folheto["id"]]  # decisão guardada deste suplemento
            folheto["inicio"] = datetime.date.today()  # data provisória só para o relatório do pulado
            folheto["fim"] = datetime.date.today()  # data provisória só para o relatório do pulado
            return (rede, folheto)  # devolve o suplemento pulado sem baixar nada
        try:  # tenta ler validade e páginas do folheto do suplemento
            html = baixar(url).decode("utf-8", "ignore")  # página do folheto no outro agregador
            periodo = re.search(r"válido durante o período de (\d{2})/(\d{2})/(\d{4}) - (\d{2})/(\d{2})/(\d{4})", html)  # validade escrita na página do suplemento
            if not periodo:  # validade não encontrada na página do suplemento
                raise RuntimeError("validade não encontrada na página")  # falha honesta sem inventar validade
            grupos = periodo.groups()  # dias, meses e anos da validade do suplemento
            folheto["inicio"] = datetime.date(int(grupos[2]), int(grupos[1]), int(grupos[0]))  # primeiro dia de validade do suplemento
            folheto["fim"] = datetime.date(int(grupos[5]), int(grupos[4]), int(grupos[3]))  # último dia de validade do suplemento
            paginas_html = sorted(set(int(n) for n in re.findall(r"\?page=(\d+)", html)))  # páginas extras do folheto no suplemento
            urls = []  # endereços das imagens das páginas do suplemento
            for numero in [1] + paginas_html:  # passa pela primeira página e pelas extras
                pagina_url = url if numero == 1 else f"{url}?page={numero}"  # endereço desta página do suplemento
                texto = baixar(pagina_url).decode("utf-8", "ignore")  # conteúdo desta página do suplemento
                urls.extend(sorted(set(re.findall(r"https://na\.leafletscdn\.com/thumbor/[^\"' ]+/com\.br/data/\d+/" + fid + r"/\d+\.jpg", texto))))  # imagens das páginas achadas nesta página
            folheto["urls"] = list(dict.fromkeys(urls))  # páginas distintas do suplemento, sem repetir a primeira
        except Exception as exc:  # suplemento falhou antes da conferência do rodapé
            folheto["erro"] = str(exc)  # guarda o erro honesto do suplemento
            folheto.setdefault("inicio", datetime.date.today())  # data provisória só para o relatório da falha
            folheto.setdefault("fim", datetime.date.today())  # data provisória só para o relatório da falha
        return (rede, folheto)  # devolve o folheto do suplemento montado
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:  # monta no máximo quatro folhetos do suplemento ao mesmo tempo
        folhetos = list(executor.map(montar_um, SUPLEMENTO_SP))  # monta todos os folhetos do suplemento em paralelo
    return folhetos  # devolve os folhetos do suplemento montados
def semear_decisoes(conn):  # aproveita o relatório da rodada anterior como decisão guardada, sem reler nada
    if not os.path.exists(RELATORIO):  # sem relatório anterior, nada para aproveitar
        return 0  # nenhuma decisão aproveitada do relatório
    try:  # tenta ler o relatório da rodada anterior
        relatorio = json.load(open(RELATORIO, encoding="utf-8"))  # relatório enumerado da rodada anterior
    except Exception:  # relatório anterior ilegível
        return 0  # nenhuma decisão aproveitada de relatório ilegível
    semeadas = 0  # contador de decisões aproveitadas do relatório
    for rede, entradas in (relatorio.get("redes") or {}).items():  # passa pelas redes do relatório anterior
        rede_real = rede  # rede do relatório, ajustada abaixo quando é suplemento
        for entrada in entradas:  # passa por cada folheto do relatório anterior
            resultado = entrada.get("resultado") or ""  # resultado guardado deste folheto no relatório
            if resultado.startswith("falhou"):  # falha antiga merece nova tentativa de verdade
                continue  # pula a falha antiga sem guardar decisão final
            if rede == "suplemento-sp":  # suplemento guarda a rede pelo identificador do folheto
                rede_real = next((r for r, u in SUPLEMENTO_SP if u.rstrip("/").endswith(str(entrada["id"]).replace("portafolhetos-", "-"))), None)  # rede do suplemento achada pela lista conhecida
                if not rede_real:  # suplemento sem rede conhecida não é semeado
                    continue  # pula o suplemento sem rede conhecida
            guardar_decisao(conn, rede_real, entrada["id"], resultado, entrada.get("lojas") or [], entrada.get("itens") or 0)  # guarda a decisão do relatório anterior
            semeadas += 1  # conta mais uma decisão aproveitada
    return semeadas  # devolve quantas decisões foram aproveitadas
def main():  # roda a carga histórica única inteira e mede o tempo
    comeco = time.time()  # relógio do começo da carga histórica
    parser = argparse.ArgumentParser(description="Carga histórica única de 2 meses")  # opções da linha de comando da carga
    parser.add_argument("--desde", default=str(datetime.date.today() - datetime.timedelta(days=61)))  # primeiro dia do período da carga, padrão dois meses atrás
    parser.add_argument("--ate", default=str(datetime.date.today()))  # último dia do período da carga, padrão hoje
    args = parser.parse_args()  # lê as opções pedidas na linha de comando
    desde = datetime.date.fromisoformat(args.desde)  # primeiro dia do período como data
    ate = datetime.date.fromisoformat(args.ate)  # último dia do período como data
    conn = banco.conectar()  # conexão principal da carga histórica
    banco.garantir_schema(conn)  # garante as tabelas uma vez só no começo
    semeadas = semear_decisoes(conn)  # aproveita decisões da rodada anterior sem reler
    candidatas = lojas_candidatas(conn)  # lojas candidatas por rede, do cadastro atual
    varredura.log(f"Carga histórica única {desde} a {ate}: {semeadas} decisões aproveitadas, candidatas { {rede: list(lojas) for rede, lojas in candidatas.items()} }")  # registra começo, decisões aproveitadas e candidatas
    relatorio = {"desde": str(desde), "ate": str(ate), "redes": {}}  # relatório novo desta rodada da carga
    tarefas = []  # folhetos para conferir, de todas as redes e do suplemento
    for rede in REDES_ARQUIVO:  # passa por cada rede do arquivo de encartes
        folhetos = enumerar(rede, desde, ate)  # folhetos arquivados desta rede no período
        varredura.log(f"Carga histórica {rede}: {len(folhetos)} folhetos arquivados no período")  # registra quantos folhetos a rede tem
        tarefas.extend((rede, folheto, None) for folheto in folhetos)  # junta os folhetos desta rede nas tarefas
    with conn.cursor() as cur:  # abre o cursor das decisões guardadas do suplemento
        cur.execute("SELECT folheto_id, resultado, lojas, itens FROM carga_historica_registro WHERE folheto_id LIKE 'portafolhetos-%' AND resultado NOT LIKE 'falhou%'")  # decisões guardadas do suplemento, sem as falhas
        pulados_suplemento = {linha[0]: {"resultado": linha[1], "lojas": linha[2], "itens": linha[3], "pulado": True} for linha in cur.fetchall()}  # suplementos já decididos, para pular sem baixar
    conn.commit()  # fecha a transação da procura para não travar os fios de conferência
    for rede, folheto in folhetos_suplemento(pulados_suplemento):  # passa pelos folhetos do suplemento
        if folheto.get("pulado"):  # suplemento já decidido, entra no relatório sem baixar nem ler
            relatorio["redes"].setdefault("suplemento-sp", []).append({"id": folheto["id"], "url": folheto["url"], **folheto["pulado"]})  # registra o suplemento pulado no relatório
        elif folheto.get("erro"):  # suplemento falhou antes da conferência
            relatorio["redes"].setdefault("suplemento-sp", []).append({"id": folheto["id"], "url": folheto["url"], "resultado": f"falhou: {folheto['erro']}", "lojas": [], "itens": 0})  # registra a falha honesta do suplemento
        else:  # suplemento com validade e páginas prontas
            tarefas.append((rede, folheto, folheto.get("urls")))  # junta o suplemento nas tarefas de conferência
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:  # confere no máximo três folhetos ao mesmo tempo
        futuros = {executor.submit(conferir_folheto, rede, folheto, candidatas[rede], urls): (rede, folheto) for rede, folheto, urls in tarefas}  # dispara a conferência de todos os folhetos
        for futuro in concurrent.futures.as_completed(futuros):  # recebe cada folheto conforme ele termina
            rede, folheto = futuros[futuro]  # rede e folheto que acabaram de terminar
            entrada = futuro.result()  # resultado da conferência deste folheto
            chave_relatorio = "suplemento-sp" if str(folheto["id"]).startswith("portafolhetos-") else rede  # grupo do relatório deste folheto
            relatorio["redes"].setdefault(chave_relatorio, []).append(entrada)  # guarda o resultado no relatório
            varredura.log(f"Carga histórica {rede} {folheto['id']} {folheto['inicio']} a {folheto['fim']}: {entrada['resultado']} lojas={entrada.get('lojas')} itens={entrada.get('itens')} pulado={entrada.get('pulado', False)}")  # registra o resultado deste folheto
    for entradas in relatorio["redes"].values():  # passa pelos grupos do relatório para ordenar
        entradas.sort(key=lambda entrada: str(entrada["id"]))  # ordena os folhetos de cada grupo pelo identificador
    relatorio["tempo_total_segundos"] = round(time.time() - comeco, 1)  # tempo total medido da carga histórica
    with open(RELATORIO, "w", encoding="utf-8") as arquivo:  # abre o relatório para gravar esta rodada
        json.dump(relatorio, arquivo, ensure_ascii=False, indent=1)  # grava o relatório enumerado da carga
    varredura.regenerar_dados_json(conn)  # regenera os dados da página com o histórico novo
    linhas_csv = varredura.exportar_csv(conn)  # exporta o histórico completo em planilha
    conn.close()  # fecha a conexão principal da carga
    resumo = {rede: len(entradas) for rede, entradas in relatorio["redes"].items()}  # quantos folhetos cada grupo conferiu
    varredura.log(f"Carga histórica única terminou em {relatorio['tempo_total_segundos']}s: {resumo}, histórico com {linhas_csv} linhas")  # registra o fim medido da carga
    print(json.dumps({"tempo_total_segundos": relatorio["tempo_total_segundos"], "folhetos_por_grupo": resumo, "linhas_historico_csv": linhas_csv}, ensure_ascii=False))  # mostra o resumo medido da carga
if __name__ == "__main__":  # este arquivo foi chamado direto na linha de comando
    main()  # roda a carga histórica única inteira
