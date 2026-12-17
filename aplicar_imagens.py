#!/usr/bin/env python3  # programa que aplica foto oficial auditada aos produtos
"""Aplica imagens oficiais casadas (imagens-mapa.json) aos produtos.  # explicação geral do programa
Baixa cada imagem da origem, salva em site/img/produtos/ e liga no  # foto salva no site
banco com procedência. Só entra imagem com casamento forte já  # só foto auditada entra
auditado no mapa; recorte de folheto nunca é usado.  # recorte nunca é foto
"""  # fim da explicação geral
# Papel no programa: ligar foto oficial auditada a cada produto.  # papel deste arquivo
# Comentários em português em toda linha, para estudo depois.  # regra de comentários
import json  # lê o mapa de imagens auditado
import os  # caminhos dos arquivos do programa
import sys  # caminho de importação do programa
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # pasta do programa no caminho
import banco  # banco de dados do comparador
import identidade_produto as identidade  # casamento tipo, marca e medida
from varredura import baixar, log, regenerar_dados_json, salvar_imagem  # baixar, registrar e salvar foto
BASE = os.path.dirname(os.path.abspath(__file__))  # pasta onde este programa fica
def main():  # aplica o mapa auditado com procedência e regenera os dados
    with open(os.path.join(BASE, "imagens-mapa.json"), encoding="utf-8") as arquivo:  # abre o mapa auditado
        mapa = json.load(arquivo)  # mapa nome auditado para foto oficial
    conn = banco.conectar()  # abre o banco do comparador
    aplicadas = 0  # produtos que receberam foto auditada
    try:  # garante fechar o banco no fim
        banco.garantir_schema(conn)  # garante tabelas e procedência da foto
        with conn.cursor() as cur:  # abre o cursor dos produtos guardados
            cur.execute("SELECT id, nome FROM produtos")  # produtos guardados para casar com o mapa
            produtos = cur.fetchall()  # lista de produtos guardados
        for nome, info in mapa.items():  # passa por cada foto auditada do mapa
            try:  # baixar foto pode falhar sem derrubar o resto
                arquivo = salvar_imagem(baixar(info["url_origem"], timeout=30), nome)  # baixa e salva a foto oficial
            except Exception as exc:  # foto falhou nesta origem
                log(f"imagem falhou {nome}: {exc}")  # registra a falha da foto
                continue  # pula para a próxima foto auditada
            if not arquivo:  # foto pequena ou inválida não entra
                continue  # pula foto inválida
            alvo = info.get("productName_casado") or nome  # nome oficial casado no mapa
            ids = [produto_id for produto_id, nome_guardado in produtos if identidade.pode_casar(nome_guardado, alvo)[0] or identidade.pode_casar(nome_guardado, nome)[0]]  # produtos do mesmo tipo e marca
            with conn.cursor() as cur:  # abre o cursor da gravação da foto
                for produto_id in ids:  # passa pelos produtos casados
                    cur.execute("UPDATE produtos SET imagem=%s, imagem_origem=%s, imagem_url=%s WHERE id=%s", (arquivo, "mapa-auditado", info["url_origem"], produto_id))  # grava foto com procedência
                    aplicadas += cur.rowcount  # conta produto que recebeu a foto
        conn.commit()  # confirma todas as fotos auditadas
        regenerar_dados_json(conn)  # regenera os dados da página com as fotos
        log(f"Imagens aplicadas: {aplicadas} produtos a partir de {len(mapa)} fotos auditadas")  # registra o resultado
    finally:  # fecha o banco aconteça o que acontecer
        conn.close()  # fecha a conexão com o banco
if __name__ == "__main__":  # programa chamado direto
    main()  # aplica as fotos auditadas
