#!/usr/bin/env python3
"""Cria/garante a conta administradora inicial do Adenyson.

A senha temporária vem da variável SENHA_ADMIN (arquivo restrito no
servidor, fora do GitHub). Ele troca depois. As 3 lojas atuais entram
como lojas dele.
"""
# Papel no programa: criar a conta administradora inicial do Adenyson.
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco
from servidor import hash_senha


# Cria ou garante a conta administradora do Adenyson com senha vinda do ambiente e liga as lojas dele à conta.
def main():
    senha = os.environ["SENHA_ADMIN"]
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO usuarios (nome, email, senha_hash, admin) "
                "VALUES (%s,%s,%s,TRUE) "
                "ON CONFLICT (email) DO UPDATE SET admin=TRUE RETURNING id",
                ("Adenyson", "adenyson9@gmail.com", hash_senha(senha)))
            uid = cur.fetchone()[0]
            for loja in ("assai", "atacadao_tesouro", "atacadao_regis"):
                cur.execute(
                    "INSERT INTO usuario_lojas (usuario_id, loja_id) "
                    "VALUES (%s,%s) ON CONFLICT DO NOTHING", (uid, loja))
        conn.commit()
        print("admin pronto, lojas do Adenyson vinculadas")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
