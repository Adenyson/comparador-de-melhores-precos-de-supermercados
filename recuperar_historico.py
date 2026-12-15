#!/usr/bin/env python3
"""Recupera histórico verificável do último mês e registra fontes de folheto.

Fontes usadas (sem inventar preço/data):
- Folheto Assaí SP "Ofertas especiais da TV" 24-25/11/2026 (preço no app,
  lojas do estado de SP), divulgado publicamente.
- Compra real do Adenyson no Assaí Taboão Centro em 08/12/2026 (nota).
- Relatórios diários conferidos nos folhetos de 10, 11 e 14/12/2026
  (Assaí Taboão Centro e os dois Atacadão, preço no app).
Assaí/Atacadão oficiais só expõem folhetos vigentes (conferido em
15/12/2026: JSON do Assaí só tinha folhetos válidos; Wayback sem captura
das páginas de ofertas no período). Agregadores guardam folhetos passados,
mas sem região confirmada para a loja dele — não são importados como se
fossem da loja. Cada registro entra marcado com a fonte na nota.
Também cadastra a melhor fonte de folheto conhecida por mercado e o
registro (arquivo+hash) dos folhetos já baixados.
"""
# Papel no programa: recuperar histórico verificável do último mês e registrar a fonte de folheto de cada mercado.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import datetime
import hashlib
import os

import banco

BASE = os.path.dirname(os.path.abspath(__file__))

# (data, loja_id, produto, area, preco, unidade, validade_fim, nota, fonte)
REGISTROS = [
    ("2026-11-24", "assai", "Ovos brancos extra 20 unidades", "mercado", 7.90, "bandeja", "2026-11-25", "folheto recuperado: preço no app, lojas Assaí do estado de SP", "https://www.facebook.com/groups/324055906506910/permalink/1452315923680897/"),
    ("2026-11-24", "assai", "Filé de peito de frango Sadia 1kg", "misturas", 13.90, "pacote 1kg", "2026-11-25", "folheto recuperado: preço no app, lojas Assaí do estado de SP", "https://www.facebook.com/groups/324055906506910/permalink/1452315923680897/"),
    ("2026-11-24", "assai", "Molho de tomate Quero 240g", "mercado", 1.19, "sachê 240g", "2026-11-25", "folheto recuperado: preço no app, lojas Assaí do estado de SP", "https://www.facebook.com/groups/324055906506910/permalink/1452315923680897/"),
    ("2026-12-08", "assai", "Aranha da alcatra Friboi", "misturas", 45.90, "kg", None, "preço pago na compra de 08/12/2026 (nota fiscal)", None),
    ("2026-12-08", "assai", "Coxão mole Friboi", "misturas", 46.90, "kg", None, "preço pago na compra de 08/12/2026 (nota fiscal)", None),
    ("2026-12-08", "assai", "Acém fracionado Friboi", "misturas", 37.90, "kg", None, "preço pago na compra de 08/12/2026 (nota fiscal)", None),
    ("2026-12-08", "assai", "Coxão duro Friboi", "misturas", 49.90, "kg", None, "preço pago na compra de 08/12/2026 (nota fiscal)", None),
    ("2026-12-08", "assai", "Peito de frango sem osso Itabom", "misturas", 20.90, "kg", None, "preço pago na compra de 08/12/2026 (nota fiscal); peito, não filé de peito", None),
    ("2026-12-10", "assai", "Contrafilé Friboi", "misturas", 47.90, "kg", "2026-12-10", "folheto recuperado: preço no app conferido no dia", None),
    ("2026-12-10", "assai", "Coxa e sobrecoxa Lar", "misturas", 6.90, "kg", "2026-12-10", "folheto recuperado: preço conferido no dia", None),
    ("2026-12-10", "assai", "Filé de peito Lar", "misturas", 15.50, "kg", "2026-12-10", "folheto recuperado: preço conferido no dia", None),
    ("2026-12-11", "assai", "Fraldinha Friboi", "misturas", 44.90, "kg", "2026-12-13", "folheto recuperado: preço no app conferido no dia", None),
    ("2026-12-11", "assai", "Contrafilé Friboi", "misturas", 49.90, "kg", "2026-12-13", "folheto recuperado: preço no app conferido no dia", None),
    ("2026-12-11", "assai", "Filé de peito Seara 1kg", "misturas", 14.90, "pacote 1kg", "2026-12-13", "folheto recuperado: preço no app conferido no dia", None),
    ("2026-12-11", "assai", "Coxinha da asa Seara 1kg", "misturas", 10.90, "pacote 1kg", "2026-12-13", "folheto recuperado: preço no app conferido no dia", None),
    ("2026-12-14", "assai", "Coxas e sobrecoxas Copacol", "misturas", 7.99, "kg", "2026-12-17", "folheto recuperado: preço no app conferido no dia", None),
]
for loja in ("atacadao_regis", "atacadao_tesouro"):
    REGISTROS += [
        ("2026-12-14", loja, "Acém sem osso Reserva", "misturas", 43.90, "kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
        ("2026-12-14", loja, "Fraldinha Friboi", "misturas", 46.90, "kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
        ("2026-12-14", loja, "Contrafilé Reserva Friboi", "misturas", 66.90, "kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
        ("2026-12-14", loja, "Sobrecoxa Seara 1kg", "misturas", 9.90, "pacote 1kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
        ("2026-12-14", loja, "Filé de peito Sadia 1kg", "misturas", 17.90, "pacote 1kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
        ("2026-12-14", loja, "Filezinho de peito Seara 1kg", "misturas", 14.99, "pacote 1kg", "2026-12-14", "folheto recuperado: preço no app conferido no dia (mesmo folheto nos dois Atacadão)", None),
    ]

SCHEMA_EXTRA = """
CREATE TABLE IF NOT EXISTS fontes_folheto (
    loja_id TEXT PRIMARY KEY REFERENCES lojas(id),
    tipo TEXT NOT NULL,
    url TEXT,
    observacao TEXT,
    verificada_em DATE NOT NULL DEFAULT CURRENT_DATE
);
CREATE TABLE IF NOT EXISTS folhetos_registro (
    id SERIAL PRIMARY KEY,
    loja_id TEXT REFERENCES lojas(id),
    url TEXT,
    arquivo TEXT,
    sha256 TEXT,
    validade_inicio DATE,
    validade_fim DATE,
    baixado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (arquivo, sha256)
);
"""


# Classifica a fonte de um folheto pelo endereço (site oficial, agregador, arquivo da web etc.) para registrar de onde veio.
def tipo_fonte(url):
    if not url:
        return "sem folheto achável"
    if "portafolhetos" in url or "shopfully" in url:
        return "agregador de encartes"
    if "amazon" in url or "mercadolivre" in url:
        return "loja online (catálogo)"
    return "site oficial da rede"


# Grava na base o histórico recuperado do último mês, cadastra a fonte de folheto de cada mercado e registra os folhetos já baixados.
def main():
    conn = banco.conectar()
    banco.garantir_schema(conn)
    with conn.cursor() as cur:
        cur.execute(SCHEMA_EXTRA)
        # uma varredura publicada por data recuperada (idempotente)
        varreduras = {}
        for data in sorted({r[0] for r in REGISTROS}):
            cur.execute("SELECT id FROM varreduras WHERE origem=%s",
                        (f'historico-recuperado-{data}',))
            linha = cur.fetchone()
            if linha:
                varreduras[data] = linha[0]
            else:
                cur.execute(
                    "INSERT INTO varreduras (origem, status, publicada, "
                    "total_produtos, detalhes, terminada_em) VALUES "
                    "(%s,'concluida',true,0,'{}'::jsonb,now()) RETURNING id",
                    (f'historico-recuperado-{data}',))
                varreduras[data] = cur.fetchone()[0]
    inseridos = 0
    for data, loja, nome, area, preco, unidade, fim, nota, fonte in REGISTROS:
        d = datetime.date.fromisoformat(data)
        pid = banco.produto_id(conn, nome, area, None, None, d)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ofertas (varredura_id, produto_id, loja_id, data, "
                "preco_app, unidade, validade_inicio, validade_fim, nota, fonte_url) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (varredura_id, produto_id, loja_id) DO NOTHING",
                (varreduras[data], pid, loja, d, preco, unidade, d,
                 datetime.date.fromisoformat(fim) if fim else None, nota, fonte))
            inseridos += cur.rowcount
    # fontes de folheto por mercado cadastrado
    with conn.cursor() as cur:
        cur.execute("SELECT id, url_folhetos FROM lojas")
        lojas = cur.fetchall()
        for loja_id, url in lojas:
            obs = ("fonte cadastrada para a varredura diária" if url else
                   "sem site de folhetos, agregador ou rede social pública "
                   "achável em 15/12/2026; entra por cadastro manual")
            cur.execute(
                "INSERT INTO fontes_folheto (loja_id, tipo, url, observacao) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (loja_id) DO UPDATE SET "
                "tipo=EXCLUDED.tipo, url=EXCLUDED.url, "
                "observacao=EXCLUDED.observacao, verificada_em=CURRENT_DATE",
                (loja_id, tipo_fonte(url), url, obs))
        # registro dos folhetos já baixados (arquivo + hash)
        pasta = os.path.join(BASE, "folhetos")
        registrados = 0
        if os.path.isdir(pasta):
            for nome in sorted(os.listdir(pasta)):
                caminho = os.path.join(pasta, nome)
                if not os.path.isfile(caminho) or nome.endswith(".ocr.png"):
                    continue
                with open(caminho, "rb") as f:
                    sha = hashlib.sha256(f.read()).hexdigest()
                loja_id = "assai" if nome.startswith("assai") else None
                cur.execute(
                    "INSERT INTO folhetos_registro (loja_id, arquivo, sha256) "
                    "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (loja_id, nome, sha))
                registrados += cur.rowcount
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("SELECT tipo, count(*) FROM fontes_folheto GROUP BY tipo")
        print("fontes:", cur.fetchall())
        cur.execute("SELECT min(o.data), max(o.data), count(*) FROM ofertas o "
                    "JOIN varreduras v ON v.id=o.varredura_id "
                    "WHERE v.origem LIKE 'historico-recuperado%'")
        print("historico recuperado:", cur.fetchone(), "inseridos agora:", inseridos)
    conn.close()


if __name__ == "__main__":
    main()
