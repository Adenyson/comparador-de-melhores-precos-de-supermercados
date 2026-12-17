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
       o.preco_app, o.sem_preco_app, o.unidade, o.por_kg, o.por_litro, -- preço no app e valores por quilo/litro
       o.validade_inicio, o.validade_fim, o.nota -- validade do folheto e observação do preço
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
def produto_id(conn, nome, area, categoria, imagem, data):
    nome_norm = normalizar(nome)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO produtos (nome, nome_norm, area, categoria, imagem, primeira_vez, ultima_vez)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (nome_norm) DO UPDATE SET
                area = EXCLUDED.area,
                categoria = COALESCE(EXCLUDED.categoria, produtos.categoria),
                imagem = COALESCE(EXCLUDED.imagem, produtos.imagem),
                ultima_vez = GREATEST(produtos.ultima_vez, EXCLUDED.ultima_vez)
            RETURNING id
            """,
            (nome, nome_norm, area, categoria, imagem, data, data),
        )
        return cur.fetchone()[0]


# Grava vários produtos de uma vez só (em lote), devolvendo o identificador de cada um pelo nome padronizado.
def produtos_em_lote(cur, produtos, data):  # grava os produtos em lote e devolve nome padronizado -> identificador
    unicos = {}  # guarda um produto por nome padronizado, sem repetir na mesma gravação
    for item in produtos:  # passa por cada produto da lista recebida
        unicos.setdefault(normalizar(item["nome"]), item)  # primeiro produto de cada nome fica valendo
    linhas = [(item["nome"], nome_norm, item.get("area", "mercado"), item.get("categoria"), item.get("imagem"), data, data) for nome_norm, item in unicos.items()]  # monta as linhas dos produtos para gravar de uma vez
    if not linhas:  # lista vazia não grava nada
        return {}  # devolve mapa vazio quando não há produto
    gravados = psycopg2.extras.execute_values(cur, "INSERT INTO produtos (nome, nome_norm, area, categoria, imagem, primeira_vez, ultima_vez) VALUES %s ON CONFLICT (nome_norm) DO UPDATE SET area=EXCLUDED.area, categoria=COALESCE(EXCLUDED.categoria, produtos.categoria), imagem=COALESCE(EXCLUDED.imagem, produtos.imagem), ultima_vez=GREATEST(produtos.ultima_vez, EXCLUDED.ultima_vez) RETURNING nome_norm, id", linhas, fetch=True)  # grava todos os produtos numa consulta só e recebe os identificadores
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
                ofertas.append((varredura_id, pid, loja_id, dia, preco.get("preco"), bool(preco.get("sem_preco_app")), preco.get("unidade"), preco.get("por_kg"), preco.get("por_litro"), item.get("validade"), item.get("validade_inicio"), item.get("validade_fim"), item.get("nota"), item.get("fonte_url")))  # monta a linha da oferta desta loja
        if ofertas:  # só grava ofertas quando existe alguma
            psycopg2.extras.execute_values(cur, "INSERT INTO ofertas (varredura_id, produto_id, loja_id, data, preco_app, sem_preco_app, unidade, por_kg, por_litro, validade_texto, validade_inicio, validade_fim, nota, fonte_url) VALUES %s ON CONFLICT (varredura_id, produto_id, loja_id) DO NOTHING", ofertas, page_size=500)  # grava todas as ofertas numa consulta só, sem duplicar
    conn.commit()  # confirma a transação inteira de uma vez só
    return varredura_id  # devolve o identificador da varredura gravada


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
            SELECT p.nome, p.area, p.categoria, p.imagem, o.loja_id,
                   o.preco_app, o.sem_preco_app, o.unidade, o.por_kg,
                   o.por_litro, o.validade_texto, o.nota
            FROM ofertas o JOIN produtos p ON p.id = o.produto_id
            WHERE o.varredura_id = %s
            ORDER BY p.area, p.categoria, p.nome
            """, (varredura["id"],))
        linhas = cur.fetchall()
        # Produtos da varredura sem nenhuma oferta (ex.: referências de
        # limpeza fora do folheto) entram pelo registro de presença:
        cur.execute(
            "SELECT p.nome AS produto, p.area, p.categoria, p.imagem, "  # nome, área, categoria e foto do produto do histórico
            "o.loja_id, o.data, MIN(o.preco_app) AS preco, "  # loja, dia e menor preço no app daquele dia
            "MAX(o.unidade) AS unidade FROM ofertas o "  # unidade do preço guardado
            "JOIN produtos p ON p.id = o.produto_id "  # junta o cadastro do produto
            "WHERE o.varredura_id IN (SELECT id FROM varreduras WHERE publicada AND origem LIKE 'historico%' UNION SELECT MAX(id) FROM varreduras WHERE (publicada AND origem NOT LIKE 'historico%') OR origem='catalogo-online' GROUP BY iniciada_em::date, origem='catalogo-online') "  # só a última varredura de cada dia, sem duplicar preço
            "AND o.preco_app IS NOT NULL "  # só preço no app entra no histórico
            "GROUP BY p.nome, p.area, p.categoria, p.imagem, o.loja_id, "  # um ponto por produto, loja e dia
            "o.data ORDER BY p.nome, o.data")
        historico = {}
        historico_meta = {}
        for linha in cur.fetchall():
            historico.setdefault(linha["produto"], {}).setdefault(
                linha["loja_id"], []).append(
                [linha["data"].isoformat(), float(linha["preco"])])
            historico_meta[linha["produto"]] = {
                "area": linha["area"], "categoria": linha["categoria"],
                "imagem": linha["imagem"], "unidade": linha["unidade"]}
        # Cobertura do histórico por dia: quantos produtos e preços cada
        # dia guardado tem, para a tela mostrar de quando são os dados.
        cur.execute(
            "SELECT o.data, COUNT(DISTINCT o.produto_id) AS produtos, "  # dia e quantos produtos diferentes ele tem
            "COUNT(DISTINCT (o.produto_id, o.loja_id)) FILTER (WHERE o.preco_app IS NOT NULL) AS precos FROM ofertas o "  # preços contados por produto e loja, sem duplicar o dia
            "WHERE o.varredura_id IN (SELECT id FROM varreduras WHERE publicada AND origem LIKE 'historico%' UNION SELECT MAX(id) FROM varreduras WHERE publicada AND origem NOT LIKE 'historico%' GROUP BY iniciada_em::date) "  # cobertura só das varreduras válidas de cada dia
            "GROUP BY o.data ORDER BY o.data")  # um resumo por dia guardado, em ordem
        historico_cobertura = [
            {"data": linha["data"].isoformat(),
             "produtos": linha["produtos"], "precos": linha["precos"]}
            for linha in cur.fetchall()]
        cur.execute(
            "SELECT id, nome, endereco, rede, cidade, uf, ativa FROM lojas "
            "ORDER BY criada_em, nome")
        lojas_db = cur.fetchall()
    produtos = {}
    for linha in linhas:
        item = produtos.setdefault(linha["nome"], {
            "nome": linha["nome"], "area": linha["area"],
            "categoria": linha["categoria"],
            "precos": {loja["id"]: None for loja in lojas_db},
        })
        if linha["imagem"]:
            item["imagem"] = linha["imagem"]
        if linha["validade_texto"]:
            item["validade"] = linha["validade_texto"]
        if linha["nota"]:
            item["nota"] = linha["nota"]
        preco = {}
        if linha["preco_app"] is not None:
            preco["preco"] = float(linha["preco_app"])
        if linha["sem_preco_app"]:
            preco["sem_preco_app"] = True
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
    for nome, item in produtos.items():
        if nome in historico:
            item["historico"] = historico[nome]
    # Todo produto com preço guardado de dia anterior aparece na área de
    # histórico, mesmo que só tenha um dia medido: antes só entrava quem
    # tinha 2+ dias, e os dados de ontem sumiam da tela quando a varredura
    # de hoje publicava nomes lidos de outro jeito. O preço do cartão do
    # histórico é o último preço guardado de cada loja, com a data dele,
    # nunca como se fosse preço de hoje.
    data_atual = varredura["iniciada_em"].date().isoformat()
    historico_produtos = []
    for nome, por_loja in historico.items():
        dias = sorted({d for pontos in por_loja.values() for d, _ in pontos})
        if len(dias) >= 2 or dias[0] < data_atual:
            meta = historico_meta.get(nome, {})
            precos = {}
            for loja_id, pontos in por_loja.items():
                ultimo = sorted(pontos)[-1]
                precos[loja_id] = {"preco": ultimo[1], "data": ultimo[0],
                                   "unidade": meta.get("unidade")}
            item_hist = {
                "nome": nome, "area": meta.get("area"),
                "categoria": meta.get("categoria"),
                "historico": por_loja, "precos": precos,
                "primeiro_dia": dias[0], "ultimo_dia": dias[-1],
            }
            if meta.get("imagem"):
                item_hist["imagem"] = meta["imagem"]
            historico_produtos.append(item_hist)
    historico_produtos.sort(key=lambda i: i["nome"])  # histórico em ordem de nome dentro do mesmo dia
    historico_produtos.sort(key=lambda i: i["ultimo_dia"], reverse=True)  # dia mais recente primeiro no histórico
    lista = list(produtos.values())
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
        "nota": detalhes.get("nota", ""),
        "limpeza_referencias": limpeza,
        "produtos": demais,
        "historico_produtos": historico_produtos,
        "historico_cobertura": historico_cobertura,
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
