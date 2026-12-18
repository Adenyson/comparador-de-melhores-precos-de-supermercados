#!/usr/bin/env python3
"""Banco de dados do comparador de preços (PostgreSQL).

O banco é a fonte da verdade: cada varredura grava produtos e ofertas com
data, loja, preço no app, validade, área/categoria e imagem, sem apagar os
dias anteriores. A página lê a varredura publicada mais recente; o Power BI
conecta no mesmo banco com usuário somente leitura (ver README).
"""
# Papel no programa: guardar tudo no PostgreSQL (lojas, usuários, preços e histórico dia após dia).
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import os
import re
import unicodedata

import psycopg2
import psycopg2.extras

import identidade_produto as identidade  # identidade tipo, marca e medida para casar o histórico entre dias

# Cadastro inicial. O usuário pode adicionar quantas lojas quiser, de
# qualquer rede e cidade, pela tela "Minhas lojas" da página.
LOJAS = [
    ("assai", "Assaí Taboão Centro", "Rua João Batista de Oliveira, 47, Loja 0280",
     "Assaí", "Taboão da Serra", "SP",
     "https://www.assai.com.br/ofertas/sao-paulo/assai-taboao-centro", "20604"),
    ("atacadao_tesouro", "Atacadão Tesouro", "Rua do Tesouro, 680",
     "Atacadão", "Taboão da Serra", "SP",
     "https://new.atacadao.com.br/loja?storeName=taboao-da-serra-dois",
     "taboao-da-serra-dois"),
    ("atacadao_regis", "Atacadão Régis", "Rodovia Régis Bittencourt, 759",
     "Atacadão", "Taboão da Serra", "SP",
     "https://new.atacadao.com.br/loja?storeName=taboao-da-serra",
     "taboao-da-serra"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS lojas (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    endereco TEXT,
    rede TEXT,
    cidade TEXT,
    uf TEXT,
    url_folhetos TEXT,
    slug TEXT,
    ativa BOOLEAN NOT NULL DEFAULT TRUE,
    criada_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS rede TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS cidade TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS uf TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS url_folhetos TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS slug TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS ativa BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS criada_em TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS bairro TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS regiao TEXT;
ALTER TABLE lojas ADD COLUMN IF NOT EXISTS fonte_url TEXT;
CREATE TABLE IF NOT EXISTS produtos (
    id SERIAL PRIMARY KEY,
    nome TEXT NOT NULL,
    nome_norm TEXT NOT NULL UNIQUE,
    area TEXT NOT NULL,
    categoria TEXT,
    imagem TEXT,
    primeira_vez DATE NOT NULL DEFAULT CURRENT_DATE,
    ultima_vez DATE NOT NULL DEFAULT CURRENT_DATE
);
CREATE TABLE IF NOT EXISTS varreduras (
    id SERIAL PRIMARY KEY,
    iniciada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    terminada_em TIMESTAMPTZ,
    origem TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL DEFAULT 'rodando',
    publicada BOOLEAN NOT NULL DEFAULT FALSE,
    total_produtos INTEGER NOT NULL DEFAULT 0,
    detalhes JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS ofertas (
    id SERIAL PRIMARY KEY,
    varredura_id INTEGER NOT NULL REFERENCES varreduras(id),
    produto_id INTEGER NOT NULL REFERENCES produtos(id),
    loja_id TEXT NOT NULL REFERENCES lojas(id),
    data DATE NOT NULL,
    preco_app NUMERIC(10,2),
    sem_preco_app BOOLEAN NOT NULL DEFAULT FALSE,
    unidade TEXT,
    por_kg NUMERIC(10,2),
    por_litro NUMERIC(10,2),
    validade_texto TEXT,
    validade_inicio DATE,
    validade_fim DATE,
    nota TEXT,
    fonte_url TEXT,
    UNIQUE (varredura_id, produto_id, loja_id)
);
CREATE TABLE IF NOT EXISTS usuarios (
    id SERIAL PRIMARY KEY,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    admin BOOLEAN NOT NULL DEFAULT FALSE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sessoes (
    token_hash TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_em TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS usuario_lojas (
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    loja_id TEXT NOT NULL REFERENCES lojas(id) ON DELETE CASCADE,
    adicionada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_id, loja_id)
);
CREATE TABLE IF NOT EXISTS acompanhamentos (
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    produto_nome TEXT NOT NULL,
    nome_norm TEXT NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_id, nome_norm)
);
CREATE TABLE IF NOT EXISTS lista_compras (
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    produto_nome TEXT NOT NULL,
    nome_norm TEXT NOT NULL,
    quantidade INTEGER NOT NULL DEFAULT 1 CHECK (quantidade > 0),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_id, nome_norm)
);
CREATE TABLE IF NOT EXISTS redefinicoes_senha (
    token_hash TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_em TIMESTAMPTZ NOT NULL,
    usada_em TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS folhetos_registro ( -- registro de cada folheto baixado, com arquivo e resumo do conteúdo
    id SERIAL PRIMARY KEY, -- identificador interno do registro do folheto
    loja_id TEXT REFERENCES lojas(id), -- loja dona do folheto, quando conhecida
    url TEXT, -- endereço de onde o folheto foi baixado
    arquivo TEXT, -- nome do arquivo guardado no servidor
    sha256 TEXT, -- resumo do conteúdo, para reconhecer folheto repetido
    validade_inicio DATE, -- primeiro dia de validade do folheto
    validade_fim DATE, -- último dia de validade do folheto
    baixado_em TIMESTAMPTZ NOT NULL DEFAULT now(), -- quando o folheto foi baixado
    UNIQUE (arquivo, sha256) -- mesmo arquivo com mesmo conteúdo entra uma vez só
); -- fim da tabela de registro de folhetos
CREATE TABLE IF NOT EXISTS cache_ocr_pagina ( -- leitura guardada de cada página, para não reler o mesmo folheto
    sha256 TEXT PRIMARY KEY, -- resumo do conteúdo da página, chave da leitura guardada
    itens JSONB NOT NULL DEFAULT '[]'::jsonb, -- itens lidos da página (nome, preço, posição)
    lido_em TIMESTAMPTZ NOT NULL DEFAULT now() -- quando a página foi lida pela primeira vez
); -- fim da tabela de leitura guardada
CREATE TABLE IF NOT EXISTS carga_historica_registro ( -- decisão guardada de cada folheto antigo já conferido
    rede TEXT NOT NULL, -- rede do folheto antigo conferido
    folheto_id TEXT NOT NULL, -- identificador do folheto no arquivo de encartes
    resultado TEXT NOT NULL, -- o que foi decidido: importado, já importado ou não atribuível
    lojas JSONB NOT NULL DEFAULT '[]'::jsonb, -- lojas provadas pelo rodapé do folheto
    itens INTEGER NOT NULL DEFAULT 0, -- quantos itens entraram no banco
    conferido_em TIMESTAMPTZ NOT NULL DEFAULT now(), -- quando a decisão foi tomada
    PRIMARY KEY (rede, folheto_id) -- cada folheto antigo é conferido uma vez só
); -- fim da tabela da carga histórica
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS chave_identidade TEXT; -- chave do tipo, da marca e da medida do produto
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS produto TEXT; -- tipo do produto separado da marca
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS marca TEXT; -- marca separada do tipo do produto
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS tamanho TEXT; -- tamanho, peso ou volume separado
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS imagem_origem TEXT; -- procedência da foto: mapa auditado, catálogo oficial ou nenhuma
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS imagem_url TEXT; -- endereço de origem da foto verificada
ALTER TABLE ofertas ADD COLUMN IF NOT EXISTS preco_normal NUMERIC(10,2); -- preço normal do folheto, só exibição marcada, fora da comparação
CREATE INDEX IF NOT EXISTS idx_produtos_chave ON produtos (chave_identidade); -- busca rápida pela chave de identidade
CREATE INDEX IF NOT EXISTS idx_ofertas_data ON ofertas (data);
CREATE INDEX IF NOT EXISTS idx_ofertas_produto ON ofertas (produto_id, data);
CREATE INDEX IF NOT EXISTS idx_ofertas_loja ON ofertas (loja_id, data);

CREATE OR REPLACE VIEW vw_historico_precos AS -- histórico sem duplicar o mesmo dia
WITH validas AS ( -- varreduras que valem para o histórico, uma do dia por vez
    SELECT id FROM varreduras -- começa pelas varreduras publicadas
    WHERE publicada AND origem LIKE 'historico%' -- folheto antigo importado sempre vale
    UNION -- junta com a varredura comum mais recente de cada dia
    SELECT MAX(id) FROM varreduras -- só a última varredura publicada do dia conta
    WHERE publicada AND origem NOT LIKE 'historico%' -- varredura comum do dia, sem o histórico
    GROUP BY iniciada_em::date -- agrupando por dia para não duplicar preço
) -- fim das varreduras válidas do histórico
SELECT o.data, p.nome AS produto, p.area, p.categoria, l.nome AS loja, -- dia, produto e loja do preço
       o.preco_app, o.preco_normal, o.sem_preco_app, o.unidade, o.por_kg, -- app, normal marcado, unidade e por quilo o.por_litro, -- preço no app, normal marcado e valores por quilo/litro
       o.validade_inicio, o.validade_fim, o.nota, p.chave_identidade, o.preco_normal -- validade, chave do produto e normal marcado no fim
FROM ofertas o -- preços gravados de cada varredura
JOIN produtos p ON p.id = o.produto_id -- nome e área do produto
JOIN lojas l ON l.id = o.loja_id -- nome da loja do preço
JOIN validas v ON v.id = o.varredura_id; -- só varredura válida, sem duplicar o dia

CREATE OR REPLACE VIEW vw_menor_preco AS
SELECT produto, area, categoria, loja, MIN(preco_app) AS menor_preco_app,
       COUNT(*) AS dias_vistos, MIN(data) AS primeira_data, MAX(data) AS ultima_data
FROM vw_historico_precos
WHERE preco_app IS NOT NULL
GROUP BY produto, area, categoria, loja;

CREATE OR REPLACE VIEW vw_variacao_precos AS
SELECT data, produto, loja, preco_app,
       LAG(preco_app) OVER (PARTITION BY produto, loja ORDER BY data) AS preco_anterior,
       preco_app - LAG(preco_app) OVER (PARTITION BY produto, loja ORDER BY data) AS variacao
FROM vw_historico_precos
WHERE preco_app IS NOT NULL;

CREATE OR REPLACE VIEW vw_precos_atuais AS
SELECT h.*
FROM vw_historico_precos h
WHERE h.data = (SELECT MAX(data) FROM vw_historico_precos);
"""


# Padroniza o nome do produto (minúsculas, sem acento) para reconhecer o mesmo item em dias e lojas diferentes.
def normalizar(nome):
    texto = unicodedata.normalize("NFKD", nome or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


# Abre a conexão com o PostgreSQL usando as configurações do ambiente (nunca senha escrita no código).
def conectar():
    return psycopg2.connect(
        host=os.environ.get("COMPARADOR_DB_HOST", "immich_postgres"),
        port=int(os.environ.get("COMPARADOR_DB_PORT", "5432")),
        dbname=os.environ.get("COMPARADOR_DB_NAME", "comparador"),
        user=os.environ.get("COMPARADOR_DB_USER", "comparador_app"),
        password=os.environ["COMPARADOR_DB_PASSWORD"],
        connect_timeout=10,
        options="-c timezone=America/Sao_Paulo",
    )


_SCHEMA_GARANTIDO = False  # tabelas já garantidas neste processo, para não repetir a cada pedido


# Cria as tabelas se ainda não existirem, uma vez por processo: lojas, produtos, ofertas, histórico, usuários, sessões e acompanhados.
def garantir_schema(conn):  # garante as tabelas uma vez por processo, sem travar os outros fios
    global _SCHEMA_GARANTIDO  # marca do processo de que as tabelas já foram garantidas
    if _SCHEMA_GARANTIDO:  # tabelas já garantidas neste processo
        return  # não repete a criação nem trava o banco de novo
    with conn.cursor() as cur:  # abre o cursor da criação das tabelas
        cur.execute(SCHEMA)
        for loja in LOJAS:
            cur.execute(
                "INSERT INTO lojas (id, nome, endereco, rede, cidade, uf, "
                "url_folhetos, slug) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (id) DO UPDATE SET nome=EXCLUDED.nome, "
                "endereco=EXCLUDED.endereco, rede=EXCLUDED.rede, "
                "cidade=EXCLUDED.cidade, uf=EXCLUDED.uf, "
                "url_folhetos=EXCLUDED.url_folhetos, slug=EXCLUDED.slug",
                loja,
            )
    conn.commit()  # confirma as tabelas e lojas iniciais de uma vez só
    _SCHEMA_GARANTIDO = True  # marca que as tabelas já estão garantidas neste processo


# Procura o produto pelo nome padronizado; se não existir, cadastra e devolve o identificador dele.
def produto_id(conn, nome, area, categoria, imagem, data, imagem_origem=None, imagem_url=None):  # cadastra produto com procedência da foto
    nome_norm = normalizar(nome)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO produtos (nome, nome_norm, area, categoria, imagem, primeira_vez, ultima_vez, chave_identidade, imagem_origem, imagem_url, produto, marca, tamanho) -- cadastro com produto, marca e tamanho separados automaticamente
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) -- valores do cadastro do produto
            ON CONFLICT (nome_norm) DO UPDATE SET -- mesmo nome padronizado atualiza o cadastro
                chave_identidade = EXCLUDED.chave_identidade, produto = EXCLUDED.produto, marca = EXCLUDED.marca, tamanho = EXCLUDED.tamanho, -- casamento automático sempre atualizado
                area = EXCLUDED.area,
                categoria = COALESCE(EXCLUDED.categoria, produtos.categoria),
                imagem = CASE WHEN EXCLUDED.imagem_origem IS NOT NULL THEN EXCLUDED.imagem ELSE produtos.imagem END, -- só foto verificada substitui a guardada
                imagem_origem = COALESCE(EXCLUDED.imagem_origem, produtos.imagem_origem), -- procedência da foto verificada
                imagem_url = COALESCE(EXCLUDED.imagem_url, produtos.imagem_url), -- origem da foto verificada
                ultima_vez = GREATEST(produtos.ultima_vez, EXCLUDED.ultima_vez)
            RETURNING id
            """,
            (nome, nome_norm, area, categoria, imagem, data, data, identidade.chave_identidade(nome), imagem_origem, imagem_url, identidade.separar_produto_marca_limpo(nome)[0], identidade.separar_produto_marca_limpo(nome)[1], identidade.tamanho_exibicao(nome)),  # produto, marca e tamanho separados pelo sistema
        )
        return cur.fetchone()[0]


# Grava vários produtos de uma vez só (em lote), devolvendo o identificador de cada um pelo nome padronizado.
def produtos_em_lote(cur, produtos, data):  # grava os produtos em lote e devolve nome padronizado -> identificador
    unicos = {}  # guarda um produto por nome padronizado, sem repetir na mesma gravação
    for item in produtos:  # passa por cada produto da lista recebida
        unicos.setdefault(normalizar(item["nome"]), item)  # primeiro produto de cada nome fica valendo
    linhas = [(item["nome"], nome_norm, item.get("area", "mercado"), item.get("categoria"), item.get("imagem"), data, data, identidade.chave_identidade(item["nome"]), item.get("imagem_origem"), item.get("imagem_url"), identidade.separar_produto_marca_limpo(item["nome"])[0], identidade.separar_produto_marca_limpo(item["nome"])[1], identidade.tamanho_exibicao(item["nome"])) for nome_norm, item in unicos.items()]  # produto, marca e tamanho automáticos em cada linha  # linhas com procedência da foto  # linhas com a chave tipo e marca de cada produto  # monta as linhas dos produtos para gravar de uma vez
    if not linhas:  # lista vazia não grava nada
        return {}  # devolve mapa vazio quando não há produto
    gravados = psycopg2.extras.execute_values(cur, "INSERT INTO produtos (nome, nome_norm, area, categoria, imagem, primeira_vez, ultima_vez, chave_identidade, imagem_origem, imagem_url, produto, marca, tamanho) VALUES %s ON CONFLICT (nome_norm) DO UPDATE SET chave_identidade=EXCLUDED.chave_identidade, produto=EXCLUDED.produto, marca=EXCLUDED.marca, tamanho=EXCLUDED.tamanho, area=EXCLUDED.area, categoria=COALESCE(EXCLUDED.categoria, produtos.categoria), imagem=CASE WHEN EXCLUDED.imagem_origem IS NOT NULL THEN EXCLUDED.imagem ELSE produtos.imagem END, imagem_origem=COALESCE(EXCLUDED.imagem_origem, produtos.imagem_origem), imagem_url=COALESCE(EXCLUDED.imagem_url, produtos.imagem_url), ultima_vez=GREATEST(produtos.ultima_vez, EXCLUDED.ultima_vez) RETURNING nome_norm, id", linhas, fetch=True)  # grava todos os produtos numa consulta só e recebe os identificadores
    return dict(gravados)  # devolve o mapa de nome padronizado para identificador


# Grava uma varredura inteira no banco em lote, numa transação só: produtos, ofertas por loja e registro da varredura.
def gravar_varredura(conn, produtos, origem, detalhes, publicar, data=None):  # grava a varredura inteira em lote, com data própria quando é folheto antigo
    import datetime  # biblioteca de datas, usada para saber o dia da varredura
    dia = data or datetime.date.today()  # dia dos preços: hoje na varredura comum, validade inicial no folheto antigo
    with conn.cursor() as cur:  # abre o cursor da transação única desta gravação
        if origem.startswith("historico"):  # folheto antigo já importado não entra de novo
            cur.execute("SELECT id FROM varreduras WHERE origem=%s", (origem,))  # procura a importação anterior deste folheto
            anterior = cur.fetchone()  # guarda o resultado da procura
            if anterior:  # folheto antigo já estava no banco
                return anterior[0]  # devolve a varredura existente sem duplicar nada
        iniciada = dia if origem.startswith("historico") else datetime.datetime.now()  # folheto antigo guarda a data dele, varredura do dia guarda a hora de agora
        cur.execute("INSERT INTO varreduras (origem, status, publicada, total_produtos, detalhes, iniciada_em, terminada_em) VALUES (%s,%s,%s,%s,%s,%s,now()) RETURNING id", (origem, "concluida", publicar, len(produtos), psycopg2.extras.Json(detalhes or {}), iniciada))  # cria o registro da varredura com data e hora certas
        varredura_id = cur.fetchone()[0]  # guarda o identificador da varredura criada
        if publicar and not origem.startswith("historico"):  # varredura comum nova do dia substitui a anterior do mesmo dia
            cur.execute("UPDATE varreduras SET publicada=FALSE WHERE publicada AND id<>%s AND origem NOT LIKE 'historico%%' AND iniciada_em::date=%s", (varredura_id, dia))  # despublica a varredura comum anterior do mesmo dia, sem apagar o registro dela
        ids = produtos_em_lote(cur, produtos, dia)  # grava todos os produtos de uma vez e recebe os identificadores
        ofertas = []  # lista das ofertas que serão gravadas em lote
        for item in produtos:  # passa por cada produto da varredura
            pid = ids[normalizar(item["nome"])]  # identificador deste produto no banco
            for loja_id, preco in (item.get("precos") or {}).items():  # passa pelo preço de cada loja deste produto
                if preco is None:  # loja sem este produto não gera oferta
                    continue  # pula a loja sem preço deste produto
                ofertas.append((varredura_id, pid, loja_id, dia, preco.get("preco"), preco.get("preco_normal"), bool(preco.get("sem_preco_app")), preco.get("unidade"), preco.get("por_kg"), preco.get("por_litro"), item.get("validade"), item.get("validade_inicio"), item.get("validade_fim"), item.get("nota"), item.get("fonte_url")))  # monta a linha da oferta desta loja
        if ofertas:  # só grava ofertas quando existe alguma
            psycopg2.extras.execute_values(cur, "INSERT INTO ofertas (varredura_id, produto_id, loja_id, data, preco_app, preco_normal, sem_preco_app, unidade, por_kg, por_litro, validade_texto, validade_inicio, validade_fim, nota, fonte_url) VALUES %s ON CONFLICT (varredura_id, produto_id, loja_id) DO NOTHING", ofertas, page_size=500)  # grava todas as ofertas numa consulta só, sem duplicar
    conn.commit()  # confirma a transação inteira de uma vez só
    return varredura_id  # devolve o identificador da varredura gravada



_cache_grupos = {}  # grupos tipo e marca guardados
_cache_grupo_nome = {}  # grupo tipo e marca guardado por nome atual por conjunto de nomes, para a página não recalcular
def agrupar_variantes(nomes):  # agrupa variantes de nome do mesmo tipo e da mesma marca, com memória
    chave_cache = hash(tuple(sorted(nomes)))  # resumo do conjunto de nomes desta montagem
    if chave_cache not in _cache_grupos:  # conjunto de nomes ainda não agrupado neste processo
        if len(_cache_grupos) > 4:  # memória de grupos não cresce sem limite
            _cache_grupos.clear()  # limpa grupos antigos guardados
        _cache_grupos[chave_cache] = identidade.agrupar_nomes(list(nomes))  # agrupa tipo e marca uma vez só
    return _cache_grupos[chave_cache]  # devolve os grupos guardados
def grupo_do_nome(nome, grupos):  # acha o grupo tipo e marca de um nome, exato ou pelo casamento seguro
    if nome in _cache_grupo_nome:  # nome já casado neste processo
        return _cache_grupo_nome[nome]  # devolve o grupo guardado do nome
    grupo_achado = _grupo_do_nome_sem_memoria(nome, grupos)  # casa o nome com o grupo dele
    if len(_cache_grupo_nome) > 2000:  # memória de nomes não cresce sem limite
        _cache_grupo_nome.clear()  # limpa nomes antigos guardados
    _cache_grupo_nome[nome] = grupo_achado  # guarda o grupo deste nome
    return grupo_achado  # devolve o grupo do nome
def _grupo_do_nome_sem_memoria(nome, grupos):  # casa o nome com o grupo tipo e marca dele, sem memória
    for grupo in grupos:  # passa pelos grupos tipo e marca
        if nome in grupo:  # nome é uma variante conhecida do grupo
            return grupo  # devolve o grupo do nome exato
    candidatos = []  # grupos candidatos pelo casamento seguro do nome
    for grupo in grupos:  # passa pelos grupos tipo e marca
        notas = [identidade.pode_casar(nome, variante)[1] for variante in grupo if identidade.pode_casar(nome, variante)[0]]  # notas de casamento com as variantes do grupo
        if notas:  # nome casa com alguma variante deste grupo
            candidatos.append((max(notas), grupo))  # guarda a melhor nota do grupo candidato
    if not candidatos:  # nome não casa com grupo nenhum
        return None  # devolve vazio, sem inventar histórico
    candidatos.sort(key=lambda item: item[0], reverse=True)  # candidato mais forte primeiro
    if len(candidatos) > 1 and candidatos[0][0] - candidatos[1][0] < 0.01:  # dois grupos empatados é ambiguidade
        return None  # ambiguidade não casa, para não misturar marca
    return candidatos[0][1]  # devolve o grupo candidato mais forte
def serie_do_grupo(grupo, variantes):  # série de preço no app do grupo, separada por loja e por dia
    por_loja = {}  # loja para o preço de cada dia dela
    for nome in grupo:  # passa pelas variantes de nome do grupo
        for loja_id, por_dia in variantes[nome]["pontos"].items():  # passa pelas lojas e dias da variante
            for dia, ponto in por_dia.items():  # passa pelos dias guardados da loja
                atual = por_loja.setdefault(loja_id, {}).get(dia)  # preço já guardado desta loja neste dia
                if atual is None or ponto[0] < atual[0]:  # menor preço no app do dia fica valendo
                    por_loja[loja_id][dia] = ponto  # guarda o menor preço no app do dia
    return por_loja  # devolve a série separada por loja e por dia
def reprocessar_identidade(conn):  # regrava a chave tipo e marca de todos os produtos já guardados
    with conn.cursor() as cur:  # abre o cursor do reprocessamento
        cur.execute("SELECT id, nome FROM produtos")  # todos os produtos já guardados no banco
        linhas = cur.fetchall()  # produtos guardados para reprocessar
        valores = [(identidade.chave_identidade(nome), identidade.separar_produto_marca_limpo(nome)[0], identidade.separar_produto_marca_limpo(nome)[1], identidade.tamanho_exibicao(nome), produto_id) for produto_id, nome in linhas]  # chave, produto, marca e tamanho de cada produto
        psycopg2.extras.execute_batch(cur, "UPDATE produtos SET chave_identidade=%s, produto=%s, marca=%s, tamanho=%s WHERE id=%s", valores, page_size=500)  # regrava produto, marca e tamanho em lote
    conn.commit()  # confirma o reprocessamento inteiro de uma vez
    return len(valores)  # devolve quantos produtos foram reprocessados
def historico_do_produto(conn, nome, usuario_id=None):  # tabela do histórico separada em produto, marca, loja, data e preço no app
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:  # abre o cursor da tabela do histórico
        filtro_usuario = "JOIN usuario_lojas ul ON ul.loja_id=o.loja_id AND ul.usuario_id=%s " if usuario_id else ""  # logado só vê as lojas que selecionou
        parametros = (usuario_id,) if usuario_id else ()  # parâmetro do usuário logado, quando existe
        cur.execute("SELECT p.nome AS produto_nome, o.loja_id, l.nome AS loja, o.data, o.preco_app, o.preco_normal, o.sem_preco_app, o.unidade FROM ofertas o JOIN produtos p ON p.id=o.produto_id JOIN lojas l ON l.id=o.loja_id " + filtro_usuario + "WHERE (o.preco_app IS NOT NULL OR o.sem_preco_app) AND o.varredura_id IN (SELECT id FROM varreduras WHERE publicada AND origem LIKE 'historico%%' UNION SELECT MAX(id) FROM varreduras WHERE publicada AND origem NOT LIKE 'historico%%' GROUP BY iniciada_em::date) ORDER BY o.data, l.nome", parametros)  # preços no app válidos de todos os dias guardados
        linhas = cur.fetchall()  # linhas de preço no app guardadas
    variantes = {}  # variante de nome para os pontos dela por loja e dia
    nomes_loja = {}  # identificador da loja para o nome dela
    for linha in linhas:  # passa pelas linhas de preço guardadas
        nomes_loja[linha["loja_id"]] = linha["loja"]  # guarda o nome da loja
        if not identidade.nome_valido(linha["produto_nome"]):  # fragmento fora da tabela
            continue  # pula fragmento de leitura
        variante = variantes.setdefault(linha["produto_nome"], {"pontos": {}, "sem_preco": set()})  # variante de nome desta linha
        dia = linha["data"].isoformat()  # dia do preço guardado
        if linha["preco_app"] is None:  # dia guardado sem preço no app
            variante["sem_preco"].add((linha["loja_id"], dia, float(linha["preco_normal"]) if linha.get("preco_normal") is not None else None, linha.get("unidade")))  # guarda o dia sem app com o normal marcado
            continue  # sem preço não vira ponto do gráfico
        por_dia = variante["pontos"].setdefault(linha["loja_id"], {})  # dias guardados desta loja
        ponto = (float(linha["preco_app"]), linha["unidade"])  # preço no app e unidade do dia
        if dia not in por_dia or ponto[0] < por_dia[dia][0]:  # menor preço no app do dia fica valendo
            por_dia[dia] = ponto  # guarda o menor preço no app do dia
    grupos = agrupar_variantes(variantes.keys())  # grupos tipo e marca de todas as variantes
    grupo = grupo_do_nome(nome, grupos)  # grupo tipo e marca do produto pedido
    if not grupo:  # produto sem histórico casado com segurança
        produto, marca = identidade.separar_produto_marca_limpo(nome)  # produto e marca do nome pedido
        return {"produto": produto, "marca": marca, "tamanho": identidade.tamanho_exibicao(nome), "nome": nome, "historico": []}  # tabela vazia honesta, sem inventar preço
    canonico = identidade.nome_mais_limpo([(variante, max([dia for por_dia in variantes[variante]["pontos"].values() for dia in por_dia] + [dia for _loja, dia, *_resto in variantes[variante].get("sem_preco", set())] or ["1970-01-01"])) for variante in grupo])  # nome limpo mesmo só com dia sem preço  # nome mais limpo do grupo para mostrar
    produto, marca = identidade.separar_produto_marca_limpo(canonico)  # produto e marca separados do grupo
    serie = serie_do_grupo(grupo, variantes)  # série do grupo separada por loja e dia
    tabela = []  # linhas da tabela do histórico deste produto e desta marca
    for loja_id, por_dia in serie.items():  # passa pelas lojas da série, sem misturar loja
        for dia, ponto in por_dia.items():  # passa pelos dias guardados desta loja
            tabela.append({"produto": produto, "marca": marca, "tamanho": identidade.tamanho_exibicao(canonico), "loja": nomes_loja[loja_id], "data": dia, "preco_app": ponto[0], "unidade": ponto[1]})  # linha produto, marca, loja, data e preço no app
    dias_com_preco = {(linha["loja"], linha["data"]) for linha in tabela}  # dias que já têm preço no app na tabela
    for variante in grupo:  # passa pelas variantes do grupo
        for loja_id, dia, normal, unidade in variantes[variante].get("sem_preco", set()):  # passa pelos dias sem preço no app
            if (nomes_loja[loja_id], dia) not in dias_com_preco:  # dia sem app não duplica dia com preço no app
                tabela.append({"produto": produto, "marca": marca, "tamanho": identidade.tamanho_exibicao(canonico), "loja": nomes_loja[loja_id], "data": dia, "preco_app": None, "preco_normal": normal, "unidade": unidade})  # linha com normal marcado, fora da comparação
    tabela.sort(key=lambda linha: (linha["data"], linha["loja"]))  # tabela em ordem de data e de loja
    return {"produto": produto, "marca": marca, "tamanho": identidade.tamanho_exibicao(canonico), "nome": canonico, "historico": tabela}  # devolve a tabela separada por produto, marca, loja e dia

# Monta os dados que a página mostra a partir da última varredura publicada, incluindo série histórica de cada item para o gráfico de linha.
def dados_publicados(conn):
    """Monta o dados.json a partir da varredura publicada mais recente."""
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT id, iniciada_em, detalhes FROM varreduras "
            "WHERE publicada AND origem NOT LIKE %s ORDER BY id DESC LIMIT 1", ("historico-%",))
        varredura = cur.fetchone()
        if not varredura:
            return None
        cur.execute(
            """
            SELECT p.nome, p.area, p.categoria, p.imagem, p.imagem_origem, o.loja_id, -- produto, foto verificada e loja do histórico
                   o.preco_app, o.preco_normal, o.sem_preco_app, o.unidade, o.por_kg, -- app, normal marcado, unidade e por quilo
                   o.por_litro, o.validade_texto, o.nota
            FROM ofertas o JOIN produtos p ON p.id = o.produto_id
            WHERE o.varredura_id = %s
            ORDER BY p.area, p.categoria, p.nome
            """, (varredura["id"],))
        linhas = cur.fetchall()
        # Produtos da varredura sem nenhuma oferta (ex.: referências de
        # limpeza fora do folheto) entram pelo registro de presença:
        cur.execute(
            "SELECT p.nome AS produto, p.area, p.categoria, p.imagem, p.imagem_origem, "  # nome, área, categoria e foto do produto do histórico
            "o.loja_id, o.data, MIN(o.preco_app) AS preco, MIN(o.preco_normal) AS preco_normal, "  # loja, dia, menor no app e normal marcado daquele dia
            "MAX(o.unidade) AS unidade FROM ofertas o "  # unidade do preço guardado
            "JOIN produtos p ON p.id = o.produto_id "  # junta o cadastro do produto
            "WHERE o.varredura_id IN (SELECT id FROM varreduras WHERE publicada AND origem LIKE 'historico%' UNION SELECT MAX(id) FROM varreduras WHERE (publicada AND origem NOT LIKE 'historico%') OR origem='catalogo-online' GROUP BY iniciada_em::date, origem='catalogo-online') "  # só a última varredura de cada dia, sem duplicar preço
            "AND (o.preco_app IS NOT NULL OR o.sem_preco_app) "  # preço no app e dia sem preço entram no histórico
            "GROUP BY p.nome, p.area, p.categoria, p.imagem, p.imagem_origem, o.loja_id, "  # um ponto por produto, loja e dia
            "o.data, o.sem_preco_app ORDER BY p.nome, o.data")  # separa dia com preço e sem preço
        variantes = {}  # variante de nome para área, categoria, foto e pontos por loja e dia
        for linha in cur.fetchall():  # passa pelas linhas de preço no app guardadas
            variante = variantes.setdefault(linha["produto"], {"area": linha["area"], "categoria": linha["categoria"], "imagem": linha["imagem"] if linha.get("imagem_origem") else None, "pontos": {}})  # só foto verificada entra no histórico  # variante de nome desta linha
            if linha["imagem"] and linha.get("imagem_origem"):  # variante com foto verificada
                variante["imagem"] = linha["imagem"]  # guarda a foto verificada da variante
            dia = linha["data"].isoformat()  # dia guardado
            if linha["preco"] is None:  # dia sem preço no app, como Aurora na captura
                variante.setdefault("sem_preco", set()).add((linha["loja_id"], dia, float(linha["preco_normal"]) if linha.get("preco_normal") is not None else None, linha.get("unidade")))  # guarda dia sem app com normal para a tabela
                continue  # sem preço não vira ponto do gráfico
            por_dia = variante["pontos"].setdefault(linha["loja_id"], {})  # dias guardados desta loja
            ponto = (float(linha["preco"]), linha["unidade"])  # preço no app e unidade do dia
            if dia not in por_dia or ponto[0] < por_dia[dia][0]:  # menor preço no app do dia fica valendo
                por_dia[dia] = ponto  # guarda o menor preço no app do dia
        variantes = {nome: dados for nome, dados in variantes.items() if identidade.nome_valido(nome)}  # fragmento e instrução fora do histórico
        grupos = agrupar_variantes(variantes.keys())  # grupos do mesmo tipo e da mesma marca entre os dias
        historico_por_grupo = []  # série, nome limpo e produto e marca de cada grupo
        historico_por_nome = {}  # nome de variante para a série do grupo dela
        cobertura_por_dia = {}  # dia para produtos e preços guardados nele
        for grupo in grupos:  # passa pelos grupos tipo e marca
            serie = serie_do_grupo(grupo, variantes)  # série do grupo separada por loja e dia
            canonico = identidade.nome_mais_limpo([(variante, max([dia for por_dia in variantes[variante]["pontos"].values() for dia in por_dia] + [dia for _loja, dia, *_resto in variantes[variante].get("sem_preco", set())] or ["1970-01-01"])) for variante in grupo])  # nome limpo mesmo só com dia sem preço  # nome mais limpo do grupo para mostrar
            produto, marca = identidade.separar_produto_marca_limpo(canonico)  # produto e marca separados do grupo
            historico_por_grupo.append({"grupo": grupo, "serie": serie, "canonico": canonico, "canonico_bruto": grupo[0], "produto": produto, "marca": marca})  # nome limpo e variante bruta do grupo  # guarda o grupo montado
            for variante in grupo:  # passa pelas variantes de nome do grupo
                historico_por_nome[variante] = historico_por_grupo[-1]  # variante aponta para a série do grupo dela
            for loja_id, por_dia in serie.items():  # passa pelas lojas da série do grupo
                for dia in por_dia:  # passa pelos dias guardados desta loja
                    cobertura = cobertura_por_dia.setdefault(dia, {"produtos": set(), "precos": 0})  # cobertura guardada deste dia
                    cobertura["produtos"].add(canonico)  # produto tipo e marca guardado neste dia
                    cobertura["precos"] += 1  # preço guardado neste dia nesta loja
        historico_cobertura = [{"data": dia, "produtos": len(cobertura_por_dia[dia]["produtos"]), "precos": cobertura_por_dia[dia]["precos"]} for dia in sorted(cobertura_por_dia)]  # cobertura por dia em ordem, contando tipo e marca
        cur.execute(
            "SELECT id, nome, endereco, rede, cidade, uf, ativa, regiao FROM lojas "  # lojas da comparação, sem loja de exemplo
            "WHERE id NOT LIKE '%exemplo%' AND nome NOT ILIKE '%exemplo%' "  # loja de exemplo nunca aparece para a família
            "ORDER BY CASE WHEN cidade ILIKE 'Taboão%' THEN 0 WHEN cidade ILIKE 'Penedo%' THEN 1 WHEN regiao ILIKE '%Jardim São Francisco%' THEN 2 WHEN cidade ILIKE 'São Paulo%' THEN 3 ELSE 4 END, nome")  # Taboão primeiro, depois Penedo e Jardim São Francisco
        lojas_db = cur.fetchall()
    produtos = {}
    for linha in linhas:
        item = produtos.setdefault(linha["nome"], {
            "nome": linha["nome"], "area": linha["area"],
            "categoria": linha["categoria"],
            "precos": {loja["id"]: None for loja in lojas_db},
        })
        if linha["imagem"] and linha.get("imagem_origem"):  # só foto verificada vai para a tela
            item["imagem"] = linha["imagem"]  # foto verificada do produto
        if linha["validade_texto"]:
            item["validade"] = linha["validade_texto"]
        if linha["nota"]:
            item["nota"] = linha["nota"]
        preco = {}
        if linha["preco_app"] is not None:
            preco["preco"] = float(linha["preco_app"])
        if linha["sem_preco_app"]:  # loja sem preço no app deste produto
            preco["sem_preco_app"] = True  # marca que não é preço dele
        if linha.get("preco_normal") is not None:  # folheto tinha preço normal guardado
            preco["preco_normal"] = float(linha["preco_normal"])  # normal só para exibição marcada
        if linha["unidade"]:
            preco["unidade"] = linha["unidade"]
        if linha["por_kg"] is not None:
            preco["por_kg"] = float(linha["por_kg"])
        if linha["por_litro"] is not None:
            preco["por_litro"] = float(linha["por_litro"])
        item["precos"][linha["loja_id"]] = preco or None
    detalhes = varredura["detalhes"] or {}
    # Itens sem oferta em loja nenhuma (referências ausentes) são guardados
    # nos detalhes da varredura para a página mostrar o status honesto.
    for item in detalhes.get("sem_oferta", []):
        if item["nome"] not in produtos:
            produtos[item["nome"]] = item
    for nome, item in produtos.items():  # passa pelos produtos da varredura atual
        montado = historico_por_nome.get(nome)  # grupo tipo e marca deste nome, quando já guardado
        if montado is None:  # nome atual ainda não guardado com esse nome
            grupo = grupo_do_nome(nome, grupos)  # grupo tipo e marca casado com segurança
            montado = historico_por_nome.get(grupo[0]) if grupo else None  # série do grupo casado, quando existe
        produto, marca = identidade.separar_produto_marca_limpo(montado["canonico"] if montado else nome)  # produto e marca separados para a tela
        item["produto"] = produto  # tipo do produto atual
        item["marca"] = marca  # marca do produto atual
        item["tamanho"] = identidade.tamanho_exibicao(montado["canonico"] if montado else nome)  # tamanho, peso ou volume do produto atual
        item["nome_bruto"] = nome  # nome como foi lido, para conferência
        item["nome"] = identidade.nome_exibicao(montado["canonico"] if montado else nome) or nome  # nome limpo para a tela
        item["variantes"] = sorted(montado["grupo"]) if montado else [nome]  # variantes do nome para a busca achar
        area_certa, categoria_certa = identidade.classificar_exibicao(item["nome"], item.get("area"), item.get("categoria"))  # área e categoria certas pelo nome limpo
        item["area"], item["categoria"] = area_certa, categoria_certa  # categoria corrigida na tela
        if montado:  # produto atual tem histórico do mesmo tipo e da mesma marca
            item["historico"] = {loja_id: [[dia, ponto[0]] for dia, ponto in sorted(por_dia.items())] for loja_id, por_dia in montado["serie"].items()}  # série por loja e dia, sem misturar marca nem loja
            nomes_loja = {loja["id"]: loja["nome"] for loja in lojas_db}  # nome de cada loja para a tabela
            item["tabela_historico"] = [{"produto": produto, "marca": marca, "tamanho": item["tamanho"], "loja": nomes_loja.get(loja_id, loja_id), "data": dia, "preco_app": ponto[0], "unidade": ponto[1]} for loja_id, por_dia in sorted(montado["serie"].items()) for dia, ponto in sorted(por_dia.items())]  # tabela produto, marca, tamanho, loja, data e preço no app
    # Todo produto com preço guardado de dia anterior aparece na área de
    # histórico, mesmo que só tenha um dia medido: antes só entrava quem
    # tinha 2+ dias, e os dados de ontem sumiam da tela quando a varredura
    # de hoje publicava nomes lidos de outro jeito. O preço do cartão do
    # histórico é o último preço guardado de cada loja, com a data dele,
    # nunca como se fosse preço de hoje.
    data_atual = varredura["iniciada_em"].date().isoformat()  # dia da varredura atual publicada
    historico_produtos = []  # um cartão por tipo e marca guardados
    for montado in historico_por_grupo:  # passa pelos grupos tipo e marca montados
        serie = montado["serie"]  # série do grupo separada por loja e dia
        dias = sorted({dia for por_dia in serie.values() for dia in por_dia} | {dia for variante in montado["grupo"] for _loja, dia, *_resto in variantes[variante].get("sem_preco", set())})  # dias com e sem preço guardados
        if dias and (len(dias) >= 2 or dias[0] < data_atual):  # grupo com dia anterior ou vários dias entra, mesmo sem preço no app
            meta = variantes[montado.get("canonico_bruto") or montado["grupo"][0]]  # área, categoria e foto da variante do grupo
            precos = {}  # último preço guardado de cada loja, com a data dele
            for loja_id, por_dia in serie.items():  # passa pelas lojas da série, sem misturar loja
                ultimo_dia = max(por_dia)  # último dia guardado desta loja
                precos[loja_id] = {"preco": por_dia[ultimo_dia][0], "data": ultimo_dia, "unidade": por_dia[ultimo_dia][1]}  # último preço no app desta loja com a data
            area_hist, categoria_hist = identidade.classificar_exibicao(montado["canonico"], meta.get("area"), meta.get("categoria"))  # área e categoria certas do histórico
            item_hist = {"nome": identidade.nome_exibicao(montado["canonico"]) or montado["canonico"], "produto": montado["produto"], "marca": montado["marca"], "tamanho": identidade.tamanho_exibicao(montado["canonico"]), "variantes": sorted(montado["grupo"]), "area": area_hist, "categoria": categoria_hist, "historico": {loja_id: [[dia, ponto[0]] for dia, ponto in sorted(por_dia.items())] for loja_id, por_dia in serie.items()}, "precos": precos, "primeiro_dia": dias[0], "ultimo_dia": dias[-1]}  # cartão do grupo tipo e marca com série por loja
            nomes_loja = {loja["id"]: loja["nome"] for loja in lojas_db}  # nome de cada loja para a tabela do histórico
            item_hist["tabela_historico"] = [{"produto": montado["produto"], "marca": montado["marca"], "tamanho": item_hist["tamanho"], "loja": nomes_loja.get(loja_id, loja_id), "data": dia, "preco_app": ponto[0], "unidade": ponto[1]} for loja_id, por_dia in sorted(serie.items()) for dia, ponto in sorted(por_dia.items())]  # tabela produto, marca, tamanho, loja, data e preço no app
            dias_com_preco = {(linha["loja"], linha["data"]) for linha in item_hist["tabela_historico"]}  # dias que já têm preço
            for variante in montado["grupo"]:  # variantes do grupo
                for loja_id, dia, normal, unidade in variantes[variante].get("sem_preco", set()):  # dias sem preço no app
                    if (nomes_loja.get(loja_id, loja_id), dia) not in dias_com_preco:  # não duplica dia com preço no app
                        item_hist["tabela_historico"].append({"produto": montado["produto"], "marca": montado["marca"], "tamanho": item_hist["tamanho"], "loja": nomes_loja.get(loja_id, loja_id), "data": dia, "preco_app": None, "preco_normal": normal, "unidade": unidade})  # linha com normal marcado, fora da comparação
            item_hist["tabela_historico"].sort(key=lambda linha: (linha["data"], linha["loja"]))  # tabela em ordem de data e loja
            foto_grupo = next((variantes[nome].get("imagem") for nome in montado["grupo"] if variantes[nome].get("imagem")), None)  # foto verificada de alguma variante
            if foto_grupo:  # grupo com foto verificada
                item_hist["imagem"] = foto_grupo  # guarda a foto verificada no histórico
            historico_produtos.append(item_hist)  # cartão entra na área de histórico
    historico_produtos.sort(key=lambda i: i["nome"])  # histórico em ordem de nome dentro do mesmo dia
    historico_produtos.sort(key=lambda i: i["ultimo_dia"], reverse=True)  # dia mais recente primeiro no histórico
    produtos = {nome: item for nome, item in produtos.items() if identidade.nome_valido(nome) and item.get("area")}  # fragmento e linguiça de outra marca fora da tela
    lista_bruta = list(produtos.values())  # produtos atuais antes de juntar duplicados
    grupos_atuais = agrupar_variantes([item["nome_bruto"] for item in lista_bruta])  # duplicados do mesmo tipo e da mesma marca
    por_bruto = {item["nome_bruto"]: item for item in lista_bruta}  # produto atual pelo nome lido
    lista = []  # produtos atuais sem duplicado na tela
    for grupo in grupos_atuais:  # passa pelos grupos de duplicados atuais
        itens_grupo = [por_bruto[nome] for nome in grupo if nome in por_bruto]  # itens deste grupo
        if not itens_grupo:  # grupo vazio não entra
            continue  # pula grupo vazio
        itens_grupo.sort(key=lambda item: (0 if item.get("imagem") else 1, -sum(1 for preco in item.get("precos", {}).values() if preco and preco.get("preco") is not None), len(item["nome"])))  # melhor item do grupo primeiro
        principal = dict(itens_grupo[0])  # item principal do grupo duplicado
        principal["precos"] = dict(principal.get("precos") or {})  # preços do item principal
        for outro in itens_grupo[1:]:  # passa pelos duplicados do grupo
            for loja_id, preco in (outro.get("precos") or {}).items():  # passa pelos preços do duplicado
                atual = principal["precos"].get(loja_id)  # preço já guardado desta loja
                if preco and preco.get("preco") is not None and (not atual or atual.get("preco") is None or preco["preco"] < atual["preco"]):  # preço no app menor vence
                    principal["precos"][loja_id] = preco  # guarda o menor preço no app da loja
                elif preco and not atual:  # loja só tinha sem preço no app no duplicado
                    principal["precos"][loja_id] = preco  # guarda o sem preço no app da loja
            principal["variantes"] = sorted(set(principal.get("variantes", [])) | set(outro.get("variantes", [])))  # variantes de todos os duplicados para a busca
            if not principal.get("imagem") and outro.get("imagem"):  # principal sem foto verificada
                principal["imagem"] = outro["imagem"]  # foto verificada do duplicado
            if not principal.get("historico") and outro.get("historico"):  # principal sem histórico
                principal["historico"] = outro["historico"]  # histórico do duplicado
        lista.append(principal)  # grupo entra uma vez só na tela
    limpeza = [p for p in lista if p.get("area") == "limpeza"]
    demais = [p for p in lista if p.get("area") != "limpeza"]
    for item in limpeza:
        item.pop("area", None)
        item.pop("categoria", None)
    ordem_area = {"misturas": 0, "mercado": 1}
    demais.sort(key=lambda p: (ordem_area.get(p.get("area"), 9),
                               p.get("categoria") or "", p["nome"]))
    atualizado = varredura["iniciada_em"]
    return {
        "atualizado_em": atualizado.strftime("%d/%m/%Y às %H:%M"),
        "atualizado_iso": atualizado.isoformat(),
        "lojas": [{"id": l["id"], "nome": l["nome"],
                   "endereco": l["endereco"] or
                   ", ".join(x for x in [l["cidade"], l["uf"]] if x),
                   "rede": l["rede"], "cidade": l["cidade"], "uf": l["uf"],
                   "ativa": l["ativa"]} for l in lojas_db],
        "nota": (detalhes.get("nota", "").replace("extraídos automaticamente por OCR das páginas dos folhetos", "lidos automaticamente das páginas dos folhetos")),  # nota em linguagem simples, sem termo técnico
        "limpeza_referencias": limpeza,
        "produtos": demais,
        "historico_produtos": historico_produtos,
        "historico_cobertura": historico_cobertura,  # dias guardados com produtos e preços
        "historico_cobertura_lojas": [{"data": dia, "loja": loja_id, "precos": len(por_dia)} for montado in historico_por_grupo for loja_id, por_dia in montado["serie"].items() for dia in [max(por_dia)]],  # cobertura resumida por loja
    }


# Grava preços do catálogo online em lote, marcados com a fonte, para entrarem no histórico sem se misturar com preço de folheto.
def gravar_catalogo_online(conn, itens, loja_id="atacadao_tesouro"):  # grava o catálogo online em lote, marcado como catálogo
    import datetime  # biblioteca de datas, usada para saber o dia de hoje
    hoje = datetime.date.today()  # dia em que o preço do catálogo foi visto
    with conn.cursor() as cur:  # abre o cursor da transação única desta gravação
        cur.execute("SELECT id FROM varreduras WHERE origem='catalogo-online' AND iniciada_em::date=%s ORDER BY id DESC LIMIT 1", (hoje,))  # procura a gravação do catálogo de hoje
        linha = cur.fetchone()  # guarda o resultado da procura
        if linha:  # já existe gravação do catálogo hoje, reaproveita a mesma
            varredura_id = linha[0]  # identificador da gravação de hoje reaproveitada
        else:  # ainda não existe gravação do catálogo hoje
            cur.execute("INSERT INTO varreduras (origem, status, publicada, total_produtos, detalhes) VALUES ('catalogo-online','concluida',FALSE,%s,%s) RETURNING id", (len(itens), psycopg2.extras.Json({"fonte": "catálogo online Atacadão"})))  # cria o registro do catálogo de hoje
            varredura_id = cur.fetchone()[0]  # guarda o identificador do registro criado
        produtos = [{"nome": item["nome"], "area": "mercado", "categoria": "Catálogo online"} for item in itens]  # monta a lista de produtos do catálogo para gravar em lote
        ids = produtos_em_lote(cur, produtos, hoje)  # grava os produtos do catálogo de uma vez só
        ofertas = [(varredura_id, ids[normalizar(item["nome"])], loja_id, hoje, item["preco"], "catálogo online", f"Fonte: {item['fonte']} · {item['tipo_preco']} · {item['frete']}", item.get("link")) for item in itens]  # monta as linhas de preço do catálogo
        if ofertas:  # só grava quando o catálogo trouxe algum item
            psycopg2.extras.execute_values(cur, "INSERT INTO ofertas (varredura_id, produto_id, loja_id, data, preco_app, unidade, nota, fonte_url) VALUES %s ON CONFLICT (varredura_id, produto_id, loja_id) DO UPDATE SET preco_app=EXCLUDED.preco_app", ofertas, page_size=500)  # grava todos os preços do catálogo numa consulta só
    conn.commit()  # confirma a transação inteira de uma vez só
    return varredura_id  # devolve o identificador da gravação do catálogo
