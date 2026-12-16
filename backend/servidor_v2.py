"""API v2 (LangGraph). Protótipo da Fase 1: roda só em localhost, porta 8001, sem autenticação."""

import json
import logging
from contextlib import asynccontextmanager
from uuid import uuid4

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field
from sse_starlette import EventSourceResponse

from config.settings import settings
from grafo.memoria import abrir_memoria
from grafo.modelos import MODELOS, ModeloInvalido, validar_modelo
from grafo.orquestrador import Contexto, criar_orquestrador

load_dotenv()  # expõe ao LangChain variáveis do .env, como LANGSMITH_TRACING

log = logging.getLogger(__name__)

USUARIO_DEV = "dev"  # substituído pelo usuário do token do Supabase na Fase 2


class PedidoChat(BaseModel):
    mensagem: str = Field(min_length=1, max_length=20_000)
    conversa_id: str | None = Field(default=None, max_length=100)
    modelo: str | None = None


def _evento(nome: str, **dados) -> dict:
    return {"event": nome, "data": json.dumps(dados, ensure_ascii=False)}


async def _eventos_chat(grafo, pedido: PedidoChat, conversa_id: str, modelo: str):
    yield _evento("inicio", conversa_id=conversa_id, modelo=modelo)
    config = {"configurable": {"thread_id": conversa_id}, "metadata": {"usuario_id": USUARIO_DEV}}
    try:
        async for namespace, modo, dado in grafo.astream(
            {"messages": [HumanMessage(pedido.mensagem)]},
            config,
            context=Contexto(usuario_id=USUARIO_DEV, modelo=modelo),
            stream_mode=["messages", "custom"],
            subgraphs=True,
        ):
            if modo == "custom":
                yield _evento(dado.pop("tipo"), **dado)
                continue
            mensagem, meta = dado
            if namespace == () and meta.get("langgraph_node") == "model" and isinstance(mensagem, AIMessage) and mensagem.text:
                yield _evento("texto", conteudo=mensagem.text)
    except Exception:
        log.exception("Erro na conversa %s", conversa_id)
        yield _evento("erro", mensagem="Ocorreu um erro ao processar a mensagem.")
        return
    yield _evento("fim", conversa_id=conversa_id)


def criar_app(grafo=None) -> FastAPI:
    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        if grafo is not None:
            app.state.grafo = grafo
            yield
            return
        async with abrir_memoria(settings.SUPABASE_DB_URL) as memoria:
            app.state.grafo = criar_orquestrador(checkpointer=memoria)
            yield

    app = FastAPI(title="Multiagentes v2 (LangGraph)", lifespan=ciclo_de_vida)

    @app.get("/health")
    async def saude():
        return {"status": "ok"}

    @app.get("/v2/modelos")
    async def modelos():
        return {"padrao": settings.ORCHESTRATOR_MODEL_ID, "modelos": list(MODELOS)}

    @app.post("/v2/chat")
    async def chat(pedido: PedidoChat, request: Request):
        modelo = pedido.modelo or settings.ORCHESTRATOR_MODEL_ID
        try:
            validar_modelo(modelo)
        except ModeloInvalido as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        conversa_id = pedido.conversa_id or str(uuid4())
        return EventSourceResponse(_eventos_chat(request.app.state.grafo, pedido, conversa_id, modelo))

    @app.get("/v2/conversas/{conversa_id}")
    async def conversa(conversa_id: str, request: Request):
        estado = await request.app.state.grafo.aget_state({"configurable": {"thread_id": conversa_id}})
        mensagens = estado.values.get("messages", []) if estado.values else []
        if not mensagens:
            raise HTTPException(status_code=404, detail="Conversa não encontrada")
        historico = [{"papel": "usuario" if m.type == "human" else "assistente", "conteudo": m.text} for m in mensagens if m.type in ("human", "ai") and m.text]
        return {"conversa_id": conversa_id, "mensagens": historico}

    return app


app = criar_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host="127.0.0.1", port=8001)
