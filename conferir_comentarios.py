#!/usr/bin/env python3  # programa que confere comentário em português nas linhas de código
"""Confere comentário em português em toda linha de código nova ou alterada.  # explicação geral do conferidor
Arquivos novos são conferidos linha a linha por inteiro; arquivos  # arquivos novos conferidos por inteiro
alterados são conferidos nas linhas acrescentadas no Git. Linha de  # alterados conferidos nas linhas novas
código sem comentário faz a conferência falhar e mostra onde está.  # falha mostrando a linha sem comentário
"""  # fim da explicação geral do conferidor
# Papel no programa: garantir comentário em português para estudo do código.  # papel deste arquivo no programa
# Comentários em português em toda linha, para estudo depois.  # regra de comentários deste arquivo
import pathlib  # caminhos dos arquivos conferidos
import re  # padrões para reconhecer linha de código da tela
import subprocess  # roda o Git para ver as linhas acrescentadas
import sys  # encerra com erro quando falta comentário
BASE = pathlib.Path(__file__).resolve().parent  # pasta onde este programa fica
ARQUIVOS_NOVOS = ["carga_historica.py", "conferir_comentarios.py", "identidade_produto.py"]  # arquivos novos conferidos por inteiro, linha a linha
def linha_python_sem_comentario(linha):  # diz se a linha de Python é código sem comentário
    texto = linha.strip()  # linha sem espaços das pontas
    return bool(texto) and "#" not in linha and " -- " not in linha  # código precisa de comentário na linha, em Python ou no banco
def conferir_arquivos_novos():  # confere os arquivos novos inteiros, linha a linha
    problemas = []  # linhas sem comentário achadas nos arquivos novos
    total = 0  # total de linhas de código conferidas nos arquivos novos
    for nome in ARQUIVOS_NOVOS:  # passa por cada arquivo novo do programa
        for numero, linha in enumerate((BASE / nome).read_text(encoding="utf-8").splitlines(), 1):  # passa por cada linha do arquivo novo
            if linha.strip():  # linha com conteúdo entra na conferência
                total += 1  # conta mais uma linha conferida
            if linha_python_sem_comentario(linha):  # linha de código sem comentário
                problemas.append(f"{nome}:{numero}: {linha.strip()}")  # guarda onde falta comentário
    return total, problemas  # devolve total conferido e problemas achados
def conferir_linhas_alteradas():  # confere as linhas acrescentadas nos arquivos alterados
    diferenca = subprocess.run(["git", "diff", "-U0", "--", "*.py", "site/index.html"], cwd=BASE, capture_output=True, text=True).stdout  # linhas acrescentadas no Git, sem contexto
    problemas = []  # linhas alteradas sem comentário achadas
    total = 0  # total de linhas alteradas conferidas
    arquivo = ""  # arquivo da linha acrescentada sendo conferida
    for linha in diferenca.splitlines():  # passa por cada linha da diferença do Git
        if linha.startswith("+++ b/"):  # começo das linhas de um arquivo alterado
            arquivo = linha[6:]  # nome do arquivo alterado sendo conferido
            continue  # pula para a próxima linha da diferença
        if not linha.startswith("+") or linha.startswith("+++"):  # só linha acrescentada entra na conferência
            continue  # pula linha que não foi acrescentada
        conteudo = linha[1:]  # conteúdo da linha acrescentada, sem o sinal de mais
        if not conteudo.strip():  # linha vazia não precisa de comentário
            continue  # pula a linha vazia acrescentada
        total += 1  # conta mais uma linha alterada conferida
        if arquivo.endswith(".py") and linha_python_sem_comentario(conteudo):  # linha nova de Python sem comentário
            problemas.append(f"{arquivo}: {conteudo.strip()}")  # guarda onde falta comentário em Python
        if arquivo.endswith("index.html") and re.search(r"(function |const |let |var |return |if\(|for\(|document\.|addEventListener)", conteudo) and "//" not in conteudo:  # linha nova de programa da tela sem comentário
            problemas.append(f"{arquivo}: {conteudo.strip()}")  # guarda onde falta comentário na tela
    return total, problemas  # devolve total conferido e problemas achados
def main():  # roda a conferência de comentários e mostra o resultado
    total_novos, problemas_novos = conferir_arquivos_novos()  # confere os arquivos novos por inteiro
    total_alteradas, problemas_alteradas = conferir_linhas_alteradas()  # confere as linhas acrescentadas nos alterados
    problemas = problemas_novos + problemas_alteradas  # junta todos os problemas achados
    print(f"Arquivos novos: {total_novos} linhas conferidas, {len(problemas_novos)} sem comentário")  # mostra o resultado dos arquivos novos
    print(f"Linhas alteradas: {total_alteradas} linhas conferidas, {len(problemas_alteradas)} sem comentário")  # mostra o resultado das linhas alteradas
    for problema in problemas[:50]:  # passa pelos primeiros problemas achados
        print("SEM COMENTÁRIO:", problema)  # mostra onde falta comentário
    if problemas:  # existe linha de código sem comentário
        sys.exit(1)  # encerra com erro para a conferência falhar de verdade
    print("Comentários em português: tudo conferido, nenhuma linha nova sem comentário")  # mostra que a conferência passou
if __name__ == "__main__":  # este arquivo foi chamado direto na linha de comando
    main()  # roda a conferência de comentários
