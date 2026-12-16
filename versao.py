#!/usr/bin/env python3
"""Versão automática do comparador: <fase>.<total de commits>.

- A fase (antes do ponto) fica em versao-fase.txt e só muda quando o
  programa entra numa fase grande nova.
- O número depois do ponto é o total de commits do repositório,
  calculado sozinho: `git rev-list --count HEAD` num clone, ou a API
  pública do GitHub (cabeçalho Link) onde não há .git, como no servidor.
- Ninguém edita número de versão na mão: página, servidor, APK e o selo
  do README leem daqui.

Uso:
  python3 versao.py                 # imprime {"fase":..,"commits":..,"versao":"4.42"}
  python3 versao.py --commits       # imprime só o total de commits
  python3 versao.py --gravar        # grava site/versao.json (selo do README)
  python3 versao.py --gravar --proximo-commit
                                    # grava contando o commit que vai entrar
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
REPO = "Adenyson/comparador-de-melhores-precos-de-supermercados"


def fase():
    with open(os.path.join(BASE, "versao-fase.txt"), encoding="utf-8") as f:
        return int(f.read().strip())


def _commits_git():
    if not os.path.isdir(os.path.join(BASE, ".git")):
        return None
    try:
        saida = subprocess.run(
            ["git", "-C", BASE, "rev-list", "--count", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True)
        return int(saida.stdout.strip())
    except Exception:  # noqa: BLE001
        return None


def _commits_github():
    url = f"https://api.github.com/repos/{REPO}/commits?per_page=1"
    req = urllib.request.Request(url, headers={"User-Agent": "comparador-versao"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        link = resp.headers.get("Link", "")
    m = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link)
    return int(m.group(1)) if m else 1


def _commits_arquivo():
    try:
        with open(os.path.join(BASE, "site", "versao.json"), encoding="utf-8") as f:
            return int(json.load(f)["commits"])
    except Exception:  # noqa: BLE001
        return None


def commits():
    for fonte in (_commits_git, _commits_github, _commits_arquivo):
        try:
            total = fonte()
        except Exception:  # noqa: BLE001
            total = None
        if total:
            return total
    raise RuntimeError("não consegui contar os commits (git, GitHub e arquivo falharam)")


def dados(extra=0):
    total = commits() + extra
    f = fase()
    return {"fase": f, "commits": total, "versao": f"{f}.{total}"}


if __name__ == "__main__":
    if "--commits" in sys.argv:
        print(commits())
    elif "--gravar" in sys.argv:
        extra = 1 if "--proximo-commit" in sys.argv else 0
        d = dados(extra)
        destino = os.path.join(BASE, "site", "versao.json")
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
            f.write("\n")
        print(json.dumps(d, ensure_ascii=False))
    else:
        print(json.dumps(dados(), ensure_ascii=False))
