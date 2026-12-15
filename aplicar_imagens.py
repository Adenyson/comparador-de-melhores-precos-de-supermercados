#!/usr/bin/env python3
"""Aplica imagens oficiais casadas (imagens-mapa.json) aos produtos.

Baixa cada imagem da origem, salva em site/img/produtos/ e liga no
banco. Só entra imagem com casamento forte já auditado no mapa.
"""
# Papel no programa: ligar foto oficial auditada a cada produto.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco
from varredura import baixar, log, regenerar_dados_json, salvar_imagem

BASE = os.path.dirname(os.path.abspath(__file__))


# Lê o mapa de imagens auditado, baixa cada foto oficial, salva no site e liga a imagem ao produto no banco.
def main():
    with open(os.path.join(BASE, "imagens-mapa.json"), encoding="utf-8") as f:
        mapa = json.load(f)
    conn = banco.conectar()
    aplicadas = 0
    try:
        banco.garantir_schema(conn)
        for nome, info in mapa.items():
            try:
                arquivo = salvar_imagem(baixar(info["url_origem"], timeout=30), nome)
            except Exception as exc:  # noqa: BLE001
                log(f"imagem falhou {nome}: {exc}")
                continue
            if not arquivo:
                continue
            with conn.cursor() as cur:
                cur.execute("UPDATE produtos SET imagem=%s WHERE nome=%s",
                            (arquivo, nome))
                aplicadas += cur.rowcount
        conn.commit()
        regenerar_dados_json(conn)
        log(f"Imagens aplicadas: {aplicadas} de {len(mapa)}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
