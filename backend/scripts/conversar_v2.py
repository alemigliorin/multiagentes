"""Chat de terminal com a API v2 (LangGraph).

Com o servidor rodando (`uv run servidor_v2.py`), a partir de backend/:
    uv run python -m scripts.conversar_v2 [--modelo claude-sonnet-5-5] [--conversa ID]

Comandos: /modelo <id>  troca o modelo | /nova  começa outra conversa | /historico | /sair
"""

import argparse
import json

import httpx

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


def enviar(cliente: httpx.Client, mensagem: str, conversa_id: str | None, modelo: str | None) -> str | None:
    corpo = {"mensagem": mensagem, "conversa_id": conversa_id, "modelo": modelo}
    with cliente.stream("POST", f"{API}/v2/chat", json=corpo, timeout=None) as resposta:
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

    with httpx.Client() as cliente:
        padrao = cliente.get(f"{API}/v2/modelos").json()["padrao"]
        print(f"Conectado a {API}. Modelo: {modelo or padrao}. Comandos: /modelo <id>, /nova, /historico, /sair\n")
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
                for m in cliente.get(f"{API}/v2/conversas/{conversa_id}").json()["mensagens"]:
                    print(f"{m['papel']}: {m['conteudo'][:200]}")
                print()
            else:
                conversa_id = enviar(cliente, texto, conversa_id, modelo)
                print(f"{CINZA}(conversa {conversa_id}){NORMAL}")


if __name__ == "__main__":
    main()
