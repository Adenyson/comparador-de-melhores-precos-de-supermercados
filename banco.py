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
CREATE INDEX IF NOT EXISTS idx_ofertas_data ON ofertas (data);
CREATE INDEX IF NOT EXISTS idx_ofertas_produto ON ofertas (produto_id, data);
CREATE INDEX IF NOT EXISTS idx_ofertas_loja ON ofertas (loja_id, data);

CREATE OR REPLACE VIEW vw_historico_precos AS
SELECT o.data, p.nome AS produto, p.area, p.categoria, l.nome AS loja,
       o.preco_app, o.sem_preco_app, o.unidade, o.por_kg, o.por_litro,
       o.validade_inicio, o.validade_fim, o.nota
FROM ofertas o
JOIN produtos p ON p.id = o.produto_id
JOIN lojas l ON l.id = o.loja_id
JOIN varreduras v ON v.id = o.varredura_id AND v.publicada;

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


# Cria as tabelas se ainda não existirem: lojas, produtos, ofertas, histórico, usuários, sessões e acompanhados. Rodar de novo não apaga nada.
def garantir_schema(conn):
    with conn.cursor() as cur:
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
    conn.commit()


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


# Grava uma varredura inteira no banco: produtos, ofertas por loja e registro da varredura. Só publica para a página se a extração veio boa.
def gravar_varredura(conn, produtos, origem, detalhes, publicar):
    """produtos: lista de dicts no formato do dados.json (nome, area, categoria,
    imagem, validade, nota, precos{loja: {preco, unidade, por_kg, por_litro,
    sem_preco_app} ou None}). Retorna o id da varredura."""
    import datetime

    hoje = datetime.date.today()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO varreduras (origem, status, publicada, total_produtos, detalhes) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (origem, "concluida", publicar, len(produtos),
             psycopg2.extras.Json(detalhes or {})),
        )
        varredura_id = cur.fetchone()[0]
    for item in produtos:
        pid = produto_id(conn, item["nome"], item.get("area", "mercado"),
                         item.get("categoria"), item.get("imagem"), hoje)
        for loja_id, preco in (item.get("precos") or {}).items():
            if preco is None:
                continue
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO ofertas (varredura_id, produto_id, loja_id, data,
                        preco_app, sem_preco_app, unidade, por_kg, por_litro,
                        validade_texto, nota, fonte_url)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (varredura_id, produto_id, loja_id) DO NOTHING
                    """,
                    (varredura_id, pid, loja_id, hoje,
                     preco.get("preco"), bool(preco.get("sem_preco_app")),
                     preco.get("unidade"), preco.get("por_kg"),
                     preco.get("por_litro"), item.get("validade"),
                     item.get("nota"), item.get("fonte_url")),
                )
    with conn.cursor() as cur:
        cur.execute("UPDATE varreduras SET terminada_em=now() WHERE id=%s",
                    (varredura_id,))
    conn.commit()
    return varredura_id


# Monta os dados que a página mostra a partir da última varredura publicada, incluindo série histórica de cada item para o gráfico de linha.
def dados_publicados(conn):
    """Monta o dados.json a partir da varredura publicada mais recente."""
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT id, iniciada_em, detalhes FROM varreduras "
            "WHERE publicada AND origem NOT LIKE %s ORDER BY id DESC LIMIT 1", ("historico-recuperado%",))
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
            "SELECT p.nome AS produto, p.area, p.categoria, p.imagem, "
            "o.loja_id, o.data, MIN(o.preco_app) AS preco, "
            "MAX(o.unidade) AS unidade FROM ofertas o "
            "JOIN produtos p ON p.id = o.produto_id "
            "JOIN varreduras v ON v.id = o.varredura_id AND "
            "(v.publicada OR v.origem = 'catalogo-online') "
            "WHERE o.preco_app IS NOT NULL "
            "GROUP BY p.nome, p.area, p.categoria, p.imagem, o.loja_id, "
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
            "SELECT o.data, COUNT(DISTINCT o.produto_id) AS produtos, "
            "COUNT(o.preco_app) AS precos FROM ofertas o "
            "JOIN varreduras v ON v.id = o.varredura_id AND v.publicada "
            "GROUP BY o.data ORDER BY o.data")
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
    historico_produtos.sort(
        key=lambda i: (i["ultimo_dia"], i["nome"]), reverse=True)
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


# Grava preços do catálogo online marcados com a fonte, para entrarem no histórico sem se misturar com preço de folheto.
def gravar_catalogo_online(conn, itens, loja_id="atacadao_tesouro"):
    """Grava preços do catálogo online no histórico, com a fonte marcada
    na nota e na unidade — nunca como preço no app de folheto."""
    import datetime
    hoje = datetime.date.today()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM varreduras WHERE origem='catalogo-online' "
            "AND iniciada_em::date=%s ORDER BY id DESC LIMIT 1", (hoje,))
        linha = cur.fetchone()
        if linha:
            varredura_id = linha[0]
        else:
            cur.execute(
                "INSERT INTO varreduras (origem, status, publicada, "
                "total_produtos, detalhes) VALUES ('catalogo-online',"
                "'concluida', FALSE, %s, %s) RETURNING id",
                (len(itens), psycopg2.extras.Json(
                    {"fonte": "catálogo online Atacadão"})))
            varredura_id = cur.fetchone()[0]
    for item in itens:
        pid = produto_id(conn, item["nome"], "mercado",
                         "Catálogo online", None, hoje)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ofertas (varredura_id, produto_id, loja_id, "
                "data, preco_app, unidade, nota, fonte_url) "
                "VALUES (%s,%s,%s,%s,%s,'catálogo online',%s,%s) "
                "ON CONFLICT (varredura_id, produto_id, loja_id) "
                "DO UPDATE SET preco_app=EXCLUDED.preco_app",
                (varredura_id, pid, loja_id, hoje, item["preco"],
                 f"Fonte: {item['fonte']} · {item['tipo_preco']} · "
                 f"{item['frete']}", item.get("link")))
    conn.commit()
    return varredura_id
