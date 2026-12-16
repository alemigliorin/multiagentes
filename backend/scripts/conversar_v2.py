"""Chat de terminal com a API v2 (LangGraph).

Com o servidor rodando (`uv run servidor_v2.py`), a partir de backend/:
    uv run python -m scripts.conversar_v2 [--modelo claude-sonnet-5-5] [--conversa ID]

Pede e-mail e senha da sua conta (Supabase Auth). A senha não é exibida nem gravada;
o token fica só na memória enquanto o chat roda.

Comandos: /modelo <id>  troca o modelo | /nova  começa outra conversa | /historico |
          /conversas  lista as suas conversas | /sair
"""

import argparse
import getpass
import json

import httpx
from supabase import create_client

from config.settings import settings

API = "http://127.0.0.1:8001"
CINZA, NORMAL = "\033[90m", "\033[0m"


def eventos_sse(resposta: httpx.Response):
    nome, dados = None, []
    for linha in resposta.iter_lines():
        if linha.startswith("event:"):
            nome = linha[6:].strip()
        elif linha.startswith("data:"):
            dados.append(linha[5:].strip())
        elif not linha and nome:
            yield nome, json.loads("\n".join(dados) or "{}")
            nome, dados = None, []


class Sessao:
    """Login no Supabase; o token é renovado automaticamente quando expira."""

    def __init__(self):
        self.supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
        email = input("E-mail: ").strip()
        senha = getpass.getpass("Senha: ")
        self.supabase.auth.sign_in_with_password({"email": email, "password": senha})

    def cabecalhos(self) -> dict:
        return {"Authorization": f"Bearer {self.supabase.auth.get_session().access_token}"}


def enviar(cliente: httpx.Client, sessao: Sessao, mensagem: str, conversa_id: str | None, modelo: str | None) -> str | None:
    corpo = {"mensagem": mensagem, "conversa_id": conversa_id, "modelo": modelo}
    with cliente.stream("POST", f"{API}/v2/chat", json=corpo, headers=sessao.cabecalhos(), timeout=None) as resposta:
        if resposta.status_code != 200:
            resposta.read()
            print(f"Erro {resposta.status_code}: {resposta.text}")
            return conversa_id
        print("Assistente: ", end="", flush=True)
        for evento, dados in eventos_sse(resposta):
            if evento == "inicio":
                conversa_id = dados["conversa_id"]
            elif evento == "texto":
                print(dados["conteudo"], end="", flush=True)
            elif evento == "delegacao_inicio":
                print(f"\n{CINZA}[acionando {dados['agente']}: {dados['tarefa']}]{NORMAL}", flush=True)
            elif evento == "delegacao_fim":
                print(f"{CINZA}[{dados['agente']} concluiu]{NORMAL}\n", flush=True)
            elif evento == "erro":
                print(f"\n[erro] {dados['mensagem']}")
        print("\n")
    return conversa_id


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--modelo")
    args.add_argument("--conversa")
    opcoes = args.parse_args()
    conversa_id, modelo = opcoes.conversa, opcoes.modelo

    try:
        sessao = Sessao()
    except Exception as e:
        print(f"Login falhou: {e}")
        return

    with httpx.Client() as cliente:
        resposta = cliente.get(f"{API}/v2/modelos", headers=sessao.cabecalhos())
        if resposta.status_code != 200:
            print(f"A API recusou o acesso ({resposta.status_code}): {resposta.json().get('detail')}")
            return
        padrao = resposta.json()["padrao"]
        print(f"Conectado a {API}. Modelo: {modelo or padrao}. Comandos: /modelo <id>, /nova, /historico, /conversas, /sair\n")
        while True:
            try:
                texto = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not texto:
                continue
            if texto == "/sair":
                break
            if texto == "/nova":
                conversa_id = None
                print("Nova conversa.\n")
            elif texto.startswith("/modelo"):
                modelo = texto.split(maxsplit=1)[1] if " " in texto else None
                print(f"Modelo: {modelo or padrao}\n")
            elif texto == "/historico":
                if not conversa_id:
                    print("Nenhuma conversa ainda.\n")
                    continue
                for m in cliente.get(f"{API}/v2/conversas/{conversa_id}", headers=sessao.cabecalhos()).json()["mensagens"]:
                    print(f"{m['papel']}: {m['conteudo'][:200]}")
                print()
            elif texto == "/conversas":
                for c in cliente.get(f"{API}/v2/conversas", headers=sessao.cabecalhos()).json()["conversas"]:
                    print(f"{c['conversa_id']}  {c['titulo']}")
                print()
            else:
                conversa_id = enviar(cliente, sessao, texto, conversa_id, modelo)
                print(f"{CINZA}(conversa {conversa_id}){NORMAL}")


if __name__ == "__main__":
    main()
