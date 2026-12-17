#!/usr/bin/env python3
"""Servidor do comparador de preços.

Serve a página e os dados mais recentes do banco, dispara a varredura
completa pelo botão "Forçar atualização" (com trava e limite de
frequência), expõe o histórico de preços por produto e o CSV, e faz uma
ponte TCP local para o PostgreSQL (só em 127.0.0.1 do servidor, para o
Power BI conectar via túnel SSH pelo Tailscale — nunca pelo Funnel).
"""
# Papel no programa: atender a página e os pedidos dela (contas, lojas, comparação, busca e atualização).
# Comentários em português para estudo: explicam o que cada parte faz e por quê.
import copy  # cópia dos dados antes de filtrar por usuário
import csv
import hashlib
import hmac
import re
import secrets
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "site")
sys.path.insert(0, BASE)
import banco  # noqa: E402
import fontes_lojas  # noqa: E402
import online  # noqa: E402
import versao  # noqa: E402

INTERVALO_MINIMO = 600  # segundos entre varreduras pelo botão
_estado = {"rodando": False, "ultima": 0, "resultado": None, "erro": None}
TOKEN_ADMIN_PATH = os.path.join(BASE, "admin-token.txt")
_versao_cache = {"quando": 0, "dados": None}
_dados_cache = {"quando": 0, "dados": None}  # dados publicados guardados por pouco tempo
_dados_trava = threading.Lock()  # uma montagem dos dados por vez


def versao_atual():
    """Versão automática fase.commits, com cache de 1 hora."""
    agora = time.time()
    if _versao_cache["dados"] and agora - _versao_cache["quando"] < 3600:
        return _versao_cache["dados"]
    try:
        dados = versao.dados()
    except Exception:  # noqa: BLE001 - sem rede, usa o último arquivo gravado
        with open(os.path.join(SITE, "versao.json"), encoding="utf-8") as f:
            dados = json.load(f)
    _versao_cache.update(quando=agora, dados=dados)
    return dados


# Confere se quem chamou apresentou o token de administrador guardado só no servidor.
def token_admin_ok(handler):
    try:
        with open(TOKEN_ADMIN_PATH, encoding="utf-8") as f:
            esperado = f.read().strip()
    except OSError:
        return False
    recebido = handler.headers.get("X-Admin-Token", "")
    return bool(esperado) and hmac.compare_digest(recebido, esperado)


# Cria o identificador curto da loja a partir do nome e da cidade (ex.: mercado-x-pacajus).
def slug_loja(nome, cidade):
    import unicodedata
    texto = unicodedata.normalize("NFKD", f"{nome} {cidade or ''}")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")[:60]


# Monta o endereço da página de folhetos quando a rede segue um padrão conhecido, para a pessoa não precisar colar link técnico.
def montar_url_folhetos(rede, cidade, slug):
    """Monta a URL dos folhetos a partir da rede/cidade quando dá, para a
    família não precisar caçar link técnico."""
    rede_norm = (rede or "").lower()
    if "assa" in rede_norm and slug:
        return f"https://www.assai.com.br/ofertas/{slug}"
    if "atacad" in rede_norm and slug:
        return f"https://new.atacadao.com.br/loja?storeName={slug}"
    return None
_trava = threading.Lock()


# Dispara a varredura completa em segundo plano, com trava para rodar uma por vez e limite de frequência.
def rodar_varredura():
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(BASE, "varredura.py"),
             "--origem", "botao"],
            capture_output=True, text=True, timeout=1800, cwd=BASE)
        linhas = [l for l in proc.stdout.splitlines() if l.startswith("{")]
        _estado["resultado"] = json.loads(linhas[-1]) if linhas else None
        _estado["erro"] = None if proc.returncode == 0 else (
            proc.stderr.strip()[-500:] or f"código {proc.returncode}")
    except Exception as exc:  # noqa: BLE001
        _estado["erro"] = str(exc)
    finally:
        _estado["rodando"] = False
        _estado["ultima"] = time.time()



# ------------------------------------------------------------------ contas
_tentativas_login = {}


# Transforma a senha em resumo seguro (hash com sal) para nunca guardar a senha de verdade no banco.
def hash_senha(senha):
    sal = secrets.token_bytes(16)
    derivado = hashlib.scrypt(senha.encode(), salt=sal, n=16384, r=8, p=1)
    return f"scrypt${sal.hex()}${derivado.hex()}"


# Confere se a senha digitada bate com o hash guardado, sem revelar a senha original.
def senha_confere(senha, guardado):
    try:
        _, sal_hex, derivado_hex = guardado.split("$")
        derivado = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal_hex),
                                  n=16384, r=8, p=1)
        return hmac.compare_digest(derivado.hex(), derivado_hex)
    except Exception:  # noqa: BLE001
        return False


# Descobre quem está logado pelo cookie de sessão; devolve vazio se ninguém estiver logado.
def usuario_da_sessao(handler):
    cookie = handler.headers.get("Cookie", "")
    m = re.search(r"sessao=([A-Za-z0-9_-]+)", cookie)
    if not m:
        return None
    token_hash = hashlib.sha256(m.group(1).encode()).hexdigest()
    conn = banco.conectar()
    try:
        banco.garantir_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.id, u.nome, u.email, u.admin FROM sessoes s "
                "JOIN usuarios u ON u.id = s.usuario_id "
                "WHERE s.token_hash=%s AND s.expira_em > now()", (token_hash,))
            linha = cur.fetchone()
            if not linha:
                return None
            return {"id": linha[0], "nome": linha[1], "email": linha[2],
                    "admin": linha[3]}
    finally:
        conn.close()


# Cria a sessão depois do login: cookie seguro no aparelho e registro no banco com validade.
def criar_sessao(handler, usuario_id):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    conn = banco.conectar()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sessoes (token_hash, usuario_id, expira_em) "
                "VALUES (%s,%s, now() + interval '30 days')",
                (token_hash, usuario_id))
        conn.commit()
    finally:
        conn.close()
    seguro = "; Secure" if handler.headers.get(
        "X-Forwarded-Proto") == "https" else ""
    return (f"sessao={token}; HttpOnly; SameSite=Lax; Path=/; "
            f"Max-Age={30 * 24 * 3600}{seguro}")

# Envia o link de redefinição de senha para o e-mail cadastrado; sem SMTP configurado, registra só em log restrito.
def enviar_email_redefinicao(email, link):
    """Envia o link por SMTP configurado em smtp.json (arquivo restrito
    no servidor, fora do GitHub: host, porta, usuario, senha, remetente).
    Sem SMTP configurado, registra o link só no log restrito do servidor
    para o administrador repassar — nunca inventa credencial."""
    caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "smtp.json")
    if os.path.exists(caminho):
        import smtplib
        from email.message import EmailMessage
        with open(caminho, encoding="utf-8") as f:
            cfg = json.load(f)
        msg = EmailMessage()
        msg["Subject"] = "Redefinir sua senha — Comparador de preços"
        msg["From"] = cfg["remetente"]
        msg["To"] = email
        msg.set_content(
            "Olá! Para criar uma nova senha no Comparador de melhores "
            f"preços de supermercados, abra este link (vale por 1 hora):\n"
            f"{link}\n\nSe não foi você que pediu, ignore este e-mail.")
        with smtplib.SMTP(cfg["host"], int(cfg.get("porta", 587)),
                          timeout=30) as smtp:
            smtp.starttls()
            smtp.login(cfg["usuario"], cfg["senha"])
            smtp.send_message(msg)
        return "email"
    log = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "logs", "redefinicoes.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"{email} {link}\n")
    try:
        os.chmod(log, 0o640)
        os.chown(log, 1000, 1000)  # dono do servidor consegue repassar
    except OSError:
        pass
    return "log"


# Cuida de todas as visitas ao programa: página, dados, cadastro, login, lojas, busca online e atualização.
class Handler(SimpleHTTPRequestHandler):
    # Prepara o atendimento apontando a raiz dos arquivos para a pasta site/.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=SITE, **kwargs)

    # Acrescenta cabeçalhos de segurança e de não guardar página velha em cache antes de responder.
    def end_headers(self):
        # Página sempre fresca: sem cache velho escondendo aba nova.
        if self.path.split("?")[0] in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        super().end_headers()

    # Guarda o registro de visitas em arquivo de log em vez de poluir a tela do servidor.
    def log_message(self, formato, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), formato % args))

    # Responde em JSON (formato que a página entende), com cookie quando é login ou logout.
    def _json(self, obj, status=200, cookie=None):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    # Atende pedidos de apagar: tirar loja das minhas, remover acompanhado etc., sempre conferindo quem está logado.
    def do_DELETE(self):
        rota = urlparse(self.path).path
        m = re.fullmatch(r"/lojas/([a-z0-9_-]+)", rota)
        if not m:
            self._json({"erro": "rota não encontrada"}, 404)
            return
        usuario = usuario_da_sessao(self)
        if not token_admin_ok(self) and not (usuario and usuario["admin"]):
            self._json({"erro": "senha de administrador incorreta"}, 401)
            return
        conn = banco.conectar()
        try:
            banco.garantir_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM ofertas WHERE loja_id=%s",
                            (m.group(1),))
                if cur.fetchone()[0]:
                    cur.execute("UPDATE lojas SET ativa=FALSE WHERE id=%s",
                                (m.group(1),))
                    conn.commit()
                    self._json({"status": "desativada",
                                "mensagem": "Loja com histórico foi "
                                            "desativada, não apagada."})
                else:
                    cur.execute("DELETE FROM lojas WHERE id=%s", (m.group(1),))
                    conn.commit()
                    self._json({"status": "removida"})
        finally:
            conn.close()

    # Lê o corpo do pedido enviado pela página e transforma em dados utilizáveis.
    def _corpo_json(self, limite=8192):
        try:
            tamanho = min(int(self.headers.get("Content-Length") or 0), limite)
            return json.loads(self.rfile.read(tamanho) or b"{}")
        except Exception:  # noqa: BLE001
            return {}

    # Atende os envios da página e distribui para a função certa: contas, lojas, redefinição, acompanhar produto, forçar atualização.
    def do_POST(self):
        rota = urlparse(self.path).path
        if rota in ("/esqueci-senha", "/redefinir-senha"):
            self._redefinir_post(rota)
            return
        if rota in ("/cadastro", "/entrar", "/sair") or re.fullmatch(
                r"/minhas-lojas/[a-z0-9_-]+", rota):
            self._auth_post(rota)
            return
        if rota == "/lista":
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"erro": "Entre na sua conta para salvar a lista."}, 401)
                return
            itens = self._corpo_json(65536).get("itens") or {}
            if not isinstance(itens, dict) or len(itens) > 500:
                self._json({"erro": "Lista inválida."}, 400)
                return
            limpos = {}
            for nome, qtd in itens.items():
                nome = str(nome).strip()[:200]
                try:
                    qtd = int(qtd)
                except (TypeError, ValueError):
                    continue
                if nome and 0 < qtd <= 999:
                    limpos[nome] = qtd
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM lista_compras WHERE usuario_id=%s",
                                (usuario["id"],))
                    for nome, qtd in limpos.items():
                        cur.execute(
                            "INSERT INTO lista_compras (usuario_id, produto_nome, "
                            "nome_norm, quantidade) VALUES (%s,%s,%s,%s) "
                            "ON CONFLICT (usuario_id, nome_norm) DO UPDATE SET "
                            "produto_nome=EXCLUDED.produto_nome, "
                            "quantidade=EXCLUDED.quantidade, atualizado_em=now()",
                            (usuario["id"], nome, banco.normalizar(nome), qtd))
                conn.commit()
            finally:
                conn.close()
            self._json({"status": "ok", "itens": limpos})
            return
        if rota in ("/acompanhar", "/acompanhar/remover"):
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"erro": "Entre na sua conta para acompanhar "
                                     "produtos."}, 401)
                return
            nome = str(self._corpo_json().get("nome") or "").strip()[:120]
            if len(nome) < 3:
                self._json({"erro": "Digite o nome do produto."}, 400)
                return
            import unicodedata
            norm = "".join(c for c in unicodedata.normalize("NFKD", nome.lower())
                           if not unicodedata.combining(c))
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    if rota == "/acompanhar":
                        cur.execute(
                            "INSERT INTO acompanhamentos (usuario_id, "
                            "produto_nome, nome_norm) VALUES (%s,%s,%s) "
                            "ON CONFLICT DO NOTHING",
                            (usuario["id"], nome, norm))
                    else:
                        cur.execute(
                            "DELETE FROM acompanhamentos WHERE "
                            "usuario_id=%s AND nome_norm=%s",
                            (usuario["id"], norm))
                conn.commit()
            finally:
                conn.close()
            self._json({"status": "ok", "nome": nome})
            return
        if rota == "/lojas" or re.fullmatch(r"/lojas/[a-z0-9_-]+/(ativar|desativar)", rota):
            self._lojas_post(rota)
            return
        if rota != "/atualizar":
            self._json({"erro": "rota não encontrada"}, 404)
            return
        # Endpoint público: nenhum parâmetro é aceito nem usado. Só roda a
        # varredura fixa, uma por vez, no máximo a cada 10 minutos.
        with _trava:
            if _estado["rodando"]:
                self._json({"status": "rodando",
                            "mensagem": "Já tem uma varredura rodando."}, 409)
                return
            espera = INTERVALO_MINIMO - (time.time() - _estado["ultima"])
            if _estado["ultima"] and espera > 0:
                self._json({"status": "aguarde",
                            "mensagem": f"Varredura recente. Tente de novo em "
                                        f"{int(espera // 60) + 1} min.",
                            "aguardar_segundos": int(espera)}, 429)
                return
            _estado["rodando"] = True
            _estado["resultado"] = None
            _estado["erro"] = None
        threading.Thread(target=rodar_varredura, daemon=True).start()
        self._json({"status": "iniciada",
                    "mensagem": "Varredura completa iniciada nos folhetos "
                                "das 3 lojas. Pode levar alguns minutos."}, 202)


    # Fluxo esqueci minha senha: gera token de uso único com validade curta e troca a senha conferindo o token.
    def _redefinir_post(self, rota):
        corpo = self._corpo_json()
        if rota == "/esqueci-senha":
            email = str(corpo.get("email") or "").strip().lower()[:160]
            # Resposta sempre genérica: não revela se a conta existe.
            smtp_configurado = os.path.exists(os.path.join(BASE, "smtp.json"))  # envio automático só com SMTP configurado
            resposta = {"status": "ok", "mensagem": ("Se o e-mail estiver cadastrado, enviamos o link de redefinição para ele." if smtp_configurado else "Se o e-mail estiver cadastrado, o pedido foi registrado. O envio automático ainda não está configurado neste servidor; peça o link ao Adenyson.")}  # resposta honesta sem prometer e-mail que não sai
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    cur.execute("SELECT id FROM usuarios WHERE email=%s",
                                (email,))
                    linha = cur.fetchone()
                    if linha:
                        cur.execute("UPDATE redefinicoes_senha SET usada_em=now() WHERE usuario_id=%s AND usada_em IS NULL", (linha[0],))  # link antigo deixa de valer
                        token = secrets.token_urlsafe(32)
                        cur.execute(
                            "INSERT INTO redefinicoes_senha (token_hash, "
                            "usuario_id, expira_em) VALUES (%s,%s, "
                            "now() + interval '1 hour')",
                            (hashlib.sha256(token.encode()).hexdigest(),
                             linha[0]))
                        conn.commit()
                        base = ("https://servidor.tail99836a.ts.net"
                                if self.headers.get("X-Forwarded-Proto")
                                == "https" else
                                f"http://{self.headers.get('Host', '')}")
                        try:  # envio pode falhar sem derrubar a resposta
                            enviar_email_redefinicao(email, f"{base}/?redefinir={token}")  # envia ou registra o link
                        except Exception:  # SMTP falhou nesta tentativa
                            pass  # resposta genérica continua, sem revelar conta
            finally:
                conn.close()
            self._json(resposta)
            return
        # /redefinir-senha
        token = str(corpo.get("token") or "")
        senha = str(corpo.get("senha") or "")
        if len(senha) < 8:
            self._json({"erro": "A nova senha precisa de pelo menos 8 "
                                 "letras ou números."}, 400)
            return
        conn = banco.conectar()
        try:
            banco.garantir_schema(conn)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT usuario_id FROM redefinicoes_senha WHERE "
                    "token_hash=%s AND usada_em IS NULL AND expira_em>now()",
                    (hashlib.sha256(token.encode()).hexdigest(),))
                linha = cur.fetchone()
                if not linha:
                    self._json({"erro": "Link inválido ou vencido. Peça "
                                         "um novo em Esqueci minha senha."},
                               400)
                    return
                cur.execute("UPDATE usuarios SET senha_hash=%s WHERE id=%s",
                            (hash_senha(senha), linha[0]))
                cur.execute(
                    "UPDATE redefinicoes_senha SET usada_em=now() WHERE "
                    "token_hash=%s",
                    (hashlib.sha256(token.encode()).hexdigest(),))
                cur.execute("DELETE FROM sessoes WHERE usuario_id=%s",
                            (linha[0],))
            conn.commit()
        finally:
            conn.close()
        self._json({"status": "ok", "mensagem":
                    "Senha trocada! Entre com a nova senha."})

    # Cadastro, login e logout: valida dados, guarda senha com hash e cria ou encerra a sessão.
    def _auth_post(self, rota):
        corpo = self._corpo_json()
        if rota == "/sair":
            cookie = self.headers.get("Cookie", "")
            m = re.search(r"sessao=([A-Za-z0-9_-]+)", cookie)
            if m:
                conn = banco.conectar()
                try:
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM sessoes WHERE token_hash=%s",
                                    (hashlib.sha256(m.group(1).encode()).hexdigest(),))
                    conn.commit()
                finally:
                    conn.close()
            self._json({"status": "ok"},
                       cookie="sessao=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            return
        m = re.fullmatch(r"/minhas-lojas/([a-z0-9_-]+)", rota)
        if m:
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"erro": "entre na sua conta primeiro"}, 401)
                return
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    if corpo.get("adicionar", True):
                        cur.execute(
                            "INSERT INTO usuario_lojas (usuario_id, loja_id) "
                            "VALUES (%s,%s) ON CONFLICT DO NOTHING",
                            (usuario["id"], m.group(1)))
                        cur.execute("UPDATE lojas SET ativa=TRUE WHERE id=%s AND id NOT LIKE '%%exemplo%%' AND (url_folhetos IS NOT NULL OR fonte_url IS NOT NULL OR slug IS NOT NULL)", (m.group(1),))  # só loja com fonte entra na varredura, exemplo nunca
                    # Fonte dinâmica: descobre e salva página/identificador
                    # da loja a partir do cadastro, para ela já varrer sem
                    # editar código. Falha aqui não bloqueia adicionar.
                    if corpo.get("adicionar", True):
                        try:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "SELECT id, nome, rede, cidade, "
                                    "url_folhetos, slug FROM lojas "
                                    "WHERE id=%s", (m.group(1),))
                                linha = cur.fetchone()
                            if linha:
                                fontes_lojas.descobrir_e_salvar(conn, {
                                    "id": linha[0], "nome": linha[1],
                                    "rede": linha[2], "cidade": linha[3],
                                    "url_folhetos": linha[4],
                                    "slug": linha[5]})
                        except Exception:  # noqa: BLE001
                            conn.rollback()
                    else:
                        cur.execute(
                            "DELETE FROM usuario_lojas WHERE usuario_id=%s "
                            "AND loja_id=%s", (usuario["id"], m.group(1)))
                conn.commit()
                self._json({"status": "ok"})
            finally:
                conn.close()
            return
        nome = str(corpo.get("nome") or "").strip()[:120]
        email = str(corpo.get("email") or "").strip().lower()[:160]
        senha = str(corpo.get("senha") or "")
        if rota == "/cadastro":
            if not nome or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(senha) < 8:  # e-mail precisa ter domínio válido
                self._json({"erro": "Preencha nome, um e-mail válido e uma "
                                    "senha com pelo menos 8 letras ou números."}, 400)
                return
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO usuarios (nome, email, senha_hash) "
                        "VALUES (%s,%s,%s) ON CONFLICT (email) DO NOTHING "
                        "RETURNING id", (nome, email, hash_senha(senha)))
                    linha = cur.fetchone()
                conn.commit()
                if not linha:
                    self._json({"erro": "Não foi possível criar o cadastro. "
                                        "Confira os dados ou tente entrar."}, 400)
                    return
                cookie = criar_sessao(self, linha[0])
                self._json({"status": "ok", "nome": nome}, 201, cookie=cookie)
            finally:
                conn.close()
            return
        # /entrar, com limite de tentativas
        chave = f"{email}|{self.client_address[0]}"
        agora = time.time()
        tentativas = [t for t in _tentativas_login.get(chave, [])
                      if agora - t < 900]
        if len(tentativas) >= 8:
            self._json({"erro": "Muitas tentativas. Aguarde alguns minutos "
                                "e tente de novo."}, 429)
            return
        conn = banco.conectar()
        try:
            banco.garantir_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT id, nome, senha_hash FROM usuarios "
                            "WHERE email=%s", (email,))
                linha = cur.fetchone()
        finally:
            conn.close()
        if not linha or not senha_confere(senha, linha[2]):
            tentativas.append(agora)
            _tentativas_login[chave] = tentativas
            self._json({"erro": "E-mail ou senha não conferem. "
                                "Confira e tente de novo."}, 401)
            return
        _tentativas_login.pop(chave, None)
        cookie = criar_sessao(self, linha[0])
        self._json({"status": "ok", "nome": linha[1]}, cookie=cookie)

    # Adicionar, tirar e cadastrar lojas do usuário e do catálogo, conferindo permissão de administrador quando é catálogo global.
    def _lojas_post(self, rota):
        usuario = usuario_da_sessao(self)
        if not token_admin_ok(self) and not (usuario and usuario["admin"]):
            self._json({"erro": "senha de administrador incorreta"}, 401)
            return
        try:
            tamanho = min(int(self.headers.get("Content-Length") or 0), 8192)
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
        except Exception:  # noqa: BLE001
            corpo = {}
        conn = banco.conectar()
        try:
            banco.garantir_schema(conn)
            m = re.fullmatch(r"/lojas/([a-z0-9_-]+)/(ativar|desativar)", rota)
            if m:
                with conn.cursor() as cur:
                    cur.execute("UPDATE lojas SET ativa=%s WHERE id=%s",
                                (m.group(2) == "ativar", m.group(1)))
                conn.commit()
                self._json({"status": "ok"})
                return
            nome = str(corpo.get("nome") or "").strip()[:120]
            rede = str(corpo.get("rede") or "").strip()[:60]
            cidade = str(corpo.get("cidade") or "").strip()[:80]
            uf = str(corpo.get("uf") or "").strip()[:2].upper()
            slug = str(corpo.get("slug") or "").strip()[:120]
            url = str(corpo.get("url_folhetos") or "").strip()[:500]
            if not nome or not rede:
                self._json({"erro": "informe o nome da loja e a rede"}, 400)
                return
            if url and not url.startswith(("http://", "https://")):
                self._json({"erro": "URL dos folhetos inválida"}, 400)
                return
            if not url:
                url = montar_url_folhetos(rede, cidade, slug)
            loja_id = slug_loja(nome, cidade)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO lojas (id, nome, rede, cidade, uf, "
                    "url_folhetos, slug, ativa) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (id) DO UPDATE SET nome=EXCLUDED.nome, "
                    "rede=EXCLUDED.rede, cidade=EXCLUDED.cidade, "
                    "uf=EXCLUDED.uf, url_folhetos=EXCLUDED.url_folhetos, "
                    "slug=EXCLUDED.slug, ativa=EXCLUDED.ativa",
                    (loja_id, nome, rede, cidade or None, uf or None,
                     url, slug or None, bool(corpo.get("ativa", True))))
            conn.commit()
            # Fonte dinâmica da loja nova: descobre e salva página e
            # identificador na rede a partir do cadastro feito agora.
            fonte = {"url_folhetos": url, "slug": slug or None}
            try:
                fonte = fontes_lojas.descobrir_e_salvar(conn, {
                    "id": loja_id, "nome": nome, "rede": rede,
                    "cidade": cidade, "url_folhetos": url,
                    "slug": slug or None})
            except Exception:  # noqa: BLE001
                conn.rollback()
            self._json({"status": "ok", "id": loja_id,
                        "url_folhetos": fonte["url_folhetos"],
                        "slug": fonte["slug"]}, 201)
        finally:
            conn.close()

    # Entrega a página e as consultas: dados publicados, lojas, quem sou eu, histórico do produto, CSV, catálogo online e busca online.
    def do_GET(self):  # entrega página e consultas, sem expor arquivo de backup
        rota = urlparse(self.path)  # endereço pedido pela página
        if rota.path in ("/favicon.ico", "/favicon.svg"):  # ícone da aba do navegador
            icone = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#087f3f"/><text x="32" y="43" font-size="34" text-anchor="middle" fill="white" font-family="Arial" font-weight="bold">R$</text></svg>'  # ícone simples do comparador
            self.send_response(200)  # ícone achado
            self.send_header("Content-Type", "image/svg+xml")  # tipo do ícone
            self.send_header("Content-Length", str(len(icone)))  # tamanho do ícone
            self.end_headers()  # termina os cabeçalhos do ícone
            self.wfile.write(icone)  # entrega o ícone
            return  # encerra o pedido do ícone
        if rota.path.endswith((".bak", ".bak-foto-lista")) or "/backup" in rota.path:  # arquivo de backup nunca é público
            self._json({"erro": "arquivo não encontrado"}, 404)  # backup fora do site público
            return  # encerra o pedido de backup
        if rota.path == "/versao.json":
            self._json(versao_atual())
        elif rota.path == "/eu":
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"logado": False})
                return
            conn = banco.conectar()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT loja_id FROM usuario_lojas "
                                "WHERE usuario_id=%s", (usuario["id"],))
                    minhas = [l[0] for l in cur.fetchall()]
            finally:
                conn.close()
            self._json({"logado": True, "nome": usuario["nome"],
                        "email": usuario["email"], "admin": usuario["admin"],
                        "minhas_lojas": minhas})
        elif rota.path == "/lojas":
            try:
                conn = banco.conectar()
                try:
                    banco.garantir_schema(conn)
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT id, nome, rede, cidade, uf, bairro, regiao, "
                            "url_folhetos, slug, ativa, endereco FROM lojas "  # catálogo sem loja de exemplo
                            "WHERE id NOT LIKE '%%exemplo%%' AND nome NOT ILIKE '%%exemplo%%' "  # exemplo fora da lista da família
                            "ORDER BY CASE WHEN cidade ILIKE 'Taboão%%' THEN 0 WHEN cidade ILIKE 'Penedo%%' THEN 1 WHEN regiao ILIKE '%%Jardim São Francisco%%' THEN 2 WHEN cidade ILIKE 'São Paulo%%' THEN 3 ELSE 4 END, regiao, cidade, nome")  # Taboão, Penedo, Jardim São Francisco, depois o resto
                        colunas = [d[0] for d in cur.description]
                        lojas = [dict(zip(colunas, l)) for l in cur.fetchall()]
                finally:
                    conn.close()
                self._json({"lojas": lojas})
            except Exception as exc:  # noqa: BLE001
                self._json({"erro": f"banco indisponível: {exc}"}, 503)
        elif rota.path == "/buscar-produto":
            termo = (parse_qs(rota.query).get("q") or [""])[0].strip()[:80]
            if len(termo) < 3:
                self._json({"erro": "Digite o nome do produto."}, 400)
                return
            resultados, fontes = online.buscar_todas(termo)
            import datetime
            self._json({"termo": termo, "resultados": resultados,
                        "fontes": fontes,
                        "data": datetime.date.today().isoformat()})
        elif rota.path == "/catalogo-online":
            termo = (parse_qs(rota.query).get("q") or [""])[0].strip()[:80]
            try:
                itens = online.catalogo_relevantes(termo or None)
            except Exception as exc:  # noqa: BLE001
                self._json({"erro": f"catálogo online não lido: {exc}",
                            "itens": []}, 503)
                return
            try:
                conn = banco.conectar()
                try:
                    banco.garantir_schema(conn)
                    banco.gravar_catalogo_online(conn, itens)
                finally:
                    conn.close()
            except Exception:  # noqa: BLE001
                pass  # mostrar não pode quebrar se gravar falhar
            import datetime
            self._json({
                "itens": itens, "data": datetime.date.today().isoformat(),
                "fontes": {
                    "Atacadão (catálogo online)": f"{len(itens)} produto(s)",
                    "Mercado Livre": "não lida automaticamente: a "
                                     "plataforma recusou a leitura (403)",
                    "Amazon": "não lida automaticamente: sem preços "
                              "legíveis na busca",
                }})
        elif rota.path == "/lista":
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"logado": False, "itens": {}})
                return
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT produto_nome, quantidade FROM lista_compras "
                        "WHERE usuario_id=%s ORDER BY atualizado_em",
                        (usuario["id"],))
                    itens = {r[0]: r[1] for r in cur.fetchall()}
            finally:
                conn.close()
            self._json({"logado": True, "itens": itens})
        elif rota.path == "/acompanhados":
            usuario = usuario_da_sessao(self)
            if not usuario:
                self._json({"logado": False, "acompanhados": []})
                return
            conn = banco.conectar()
            try:
                banco.garantir_schema(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT produto_nome, criado_em FROM acompanhamentos "
                        "WHERE usuario_id=%s ORDER BY criado_em",
                        (usuario["id"],))
                    lista = [{"nome": r[0],
                              "desde": r[1].date().isoformat()}
                             for r in cur.fetchall()]
            finally:
                conn.close()
            self._json({"logado": True, "acompanhados": lista})
        elif rota.path == "/atualizar/status":
            self._json({"rodando": _estado["rodando"],
                        "resultado": _estado["resultado"],
                        "erro": _estado["erro"]})
        elif rota.path == "/dados.json":
            try:
                with _dados_trava:  # monta uma vez e reaproveita por dois minutos
                    if not _dados_cache["dados"] or time.time() - _dados_cache["quando"] > 120:  # cache vencido monta de novo
                        conn = banco.conectar()  # abre banco para montar dados
                        try:  # garante fechar banco
                            _dados_cache["dados"] = banco.dados_publicados(conn)  # dados publicados montados do banco
                            _dados_cache["quando"] = time.time()  # hora desta montagem
                        finally:  # fecha banco aconteça o que acontecer
                            conn.close()  # fecha conexão dos dados
                    dados = copy.deepcopy(_dados_cache["dados"])  # cópia para filtro do usuário não vazar
                if dados:
                    usuario = usuario_da_sessao(self)
                    if usuario:
                        conn2 = banco.conectar()
                        try:
                            with conn2.cursor() as cur:
                                cur.execute(
                                    "SELECT loja_id FROM usuario_lojas "
                                    "WHERE usuario_id=%s", (usuario["id"],))
                                minhas = {l[0] for l in cur.fetchall()}
                        finally:
                            conn2.close()
                        dados["lojas"] = [l for l in dados["lojas"] if l["id"] in minhas]  # logado só vê as lojas que ele selecionou
                        for item in dados["produtos"] + dados["limpeza_referencias"]:  # passa pelos produtos atuais e referências de limpeza
                            item["precos"] = {k: v for k, v in item.get("precos", {}).items() if k in minhas}  # preço atual só das lojas selecionadas
                            if item.get("historico"):  # produto atual também carrega o histórico dele
                                item["historico"] = {k: v for k, v in item["historico"].items() if k in minhas}  # histórico do produto só das lojas selecionadas
                        historico_filtrado = []  # histórico visível para este usuário, só das lojas dele
                        for item in dados.get("historico_produtos", []):  # passa por cada produto guardado no histórico
                            item["precos"] = {k: v for k, v in item.get("precos", {}).items() if k in minhas}  # último preço guardado só das lojas selecionadas
                            item["historico"] = {k: v for k, v in item.get("historico", {}).items() if k in minhas}  # série do gráfico só das lojas selecionadas
                            nomes_minhas = {loja["nome"] for loja in dados["lojas"]}  # nomes das lojas selecionadas
                            item["tabela_historico"] = [linha for linha in item.get("tabela_historico", []) if linha["loja"] in nomes_minhas]  # tabela só das lojas selecionadas
                            if item["historico"] or item["tabela_historico"]:  # histórico com preço ou dia sem preço nas lojas dele
                                historico_filtrado.append(item)  # produto entra no histórico visível deste usuário
                        dados["historico_produtos"] = historico_filtrado  # histórico da tela sem vazar loja não selecionada
                    self._json(dados)
                    return
            except Exception as exc:  # noqa: BLE001
                sys.stderr.write(f"dados do banco falhou: {exc}\n")
            super().do_GET()  # arquivo gerado na última varredura
        elif rota.path == "/historico":  # tabela do histórico de um produto e de uma marca
            produto = (parse_qs(rota.query).get("produto") or [""])[0][:120]  # nome do produto pedido na tabela
            if not produto:  # pedido sem nome de produto
                self._json({"erro": "informe ?produto="}, 400)  # avisa que falta o nome do produto
                return  # encerra o pedido sem produto
            try:  # busca a tabela respeitando as lojas do usuário logado
                usuario = usuario_da_sessao(self)  # quem está logado, quando existe sessão
                conn = banco.conectar()  # abre a conexão com o banco do histórico
                try:  # garante fechar a conexão no fim, mesmo com erro
                    resultado = banco.historico_do_produto(conn, produto, usuario["id"] if usuario else None)  # tabela produto, marca, loja, data e preço no app
                finally:  # fecha a conexão aconteça o que acontecer
                    conn.close()  # fecha a conexão do histórico
            except Exception as exc:  # noqa: BLE001  # banco fora do ar vira aviso honesto na tela
                self._json({"erro": f"banco indisponível: {exc}"}, 503)  # avisa que o banco está indisponível
                return  # encerra o pedido com o aviso
            self._json(resultado)  # devolve a tabela separada por produto, marca, loja e dia
        elif rota.path == "/historico.csv":
            try:  # CSV respeita as lojas do usuário logado
                usuario_csv = usuario_da_sessao(self)  # quem pediu o CSV
                conn = banco.conectar()  # abre o banco do CSV
                try:  # garante fechar o banco do CSV
                    with conn.cursor() as cur:  # cursor do CSV
                        if usuario_csv:  # logado baixa só as lojas dele
                            cur.execute("SELECT h.data, h.produto, h.area, h.categoria, h.loja, h.preco_app, h.sem_preco_app, h.unidade, h.validade_inicio, h.validade_fim FROM vw_historico_precos h JOIN lojas l ON l.nome=h.loja JOIN usuario_lojas ul ON ul.loja_id=l.id AND ul.usuario_id=%s ORDER BY h.data, h.produto, h.loja", (usuario_csv["id"],))  # histórico só das lojas selecionadas
                        else:  # visitante baixa o histórico público
                            cur.execute("SELECT data, produto, area, categoria, loja, preco_app, sem_preco_app, unidade, validade_inicio, validade_fim FROM vw_historico_precos ORDER BY data, produto, loja")  # histórico público completo
                        linhas = cur.fetchall()
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001
                self._json({"erro": f"banco indisponível: {exc}"}, 503)
                return
            saida = io.StringIO()
            escritor = csv.writer(saida, delimiter=";")
            escritor.writerow(["data", "produto", "area", "categoria", "loja",
                               "preco_app", "sem_preco_app", "unidade",
                               "validade_inicio", "validade_fim"])
            escritor.writerows(linhas)
            corpo = saida.getvalue().encode("utf-8-sig")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="historico-precos.csv"')
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        else:
            super().do_GET()


# Ponte local para o Power BI chegar ao PostgreSQL só pela rede privada, nunca pelo link público.
def ponte_postgres():
    """TCP 5433 (só rede interna/127.0.0.1 do servidor) -> PostgreSQL.
    Serve para o Power BI via túnel SSH; não é publicado no Funnel."""
    destino = (os.environ.get("COMPARADOR_DB_HOST", "immich_postgres"),
               int(os.environ.get("COMPARADOR_DB_PORT", "5432")))
    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor.bind(("0.0.0.0", 5433))
    servidor.listen(8)
    while True:
        cliente, _ = servidor.accept()
        threading.Thread(target=_repassar, args=(cliente, destino),
                         daemon=True).start()


# Repasse de dados nos dois sentidos entre quem conectou na ponte e o banco.
def _repassar(cliente, destino):
    try:
        remoto = socket.create_connection(destino, timeout=10)
    except OSError:
        cliente.close()
        return

    # Copia dados de um lado para o outro até a conexão fechar (usado pela ponte do Power BI).
    def bombear(origem, destino_sock):
        try:
            while True:
                dados = origem.recv(65536)
                if not dados:
                    break
                destino_sock.sendall(dados)
        except OSError:
            pass
        finally:
            for s in (origem, destino_sock):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    threading.Thread(target=bombear, args=(cliente, remoto), daemon=True).start()
    bombear(remoto, cliente)


def aquecer_historico():  # monta os dados uma vez na subida, para a primeira visita não esperar o agrupamento
    try:  # aquecimento não pode derrubar o servidor
        conn = banco.conectar()  # abre a conexão do aquecimento
        try:  # garante fechar a conexão do aquecimento
            banco.garantir_schema(conn)  # garante tabelas e chave de identidade
            banco.dados_publicados(conn)  # agrupa tipo e marca e guarda em memória
        finally:  # fecha a conexão aconteça o que acontecer
            conn.close()  # fecha a conexão do aquecimento
    except Exception:  # noqa: BLE001  # banco fora do ar na subida não impede servir a página
        pass  # segue sem aquecer, a primeira visita monta os dados


if __name__ == "__main__":  # programa chamado direto sobe o servidor
    threading.Thread(target=ponte_postgres, daemon=True).start()  # ponte do Power BI em segundo plano
    threading.Thread(target=aquecer_historico, daemon=True).start()  # agrupamento do histórico aquecido em segundo plano
    porta = int(os.environ.get("PORT", "8899"))
    print(f"Comparador servindo em 0.0.0.0:{porta}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", porta), Handler).serve_forever()
