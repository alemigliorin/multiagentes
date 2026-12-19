"""API do Multiagentes (LangGraph). Exige o token de login do Supabase em todas as rotas, menos /health.

Local: `uv run main.py` (porta 8000). No Docker: `uvicorn main:app --host 0.0.0.0 --port 8000`.
"""

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel, Field
from sse_starlette import EventSourceResponse

from api_v2.autenticacao import Usuario, VerificadorToken, leitor_viagens, usuario_atual, usuario_viagens
from api_v2.capas import BuscadorCapa
from api_v2.limites import LimitadorDiario, LimitadorUso, LimiteExcedido
from api_v2.roteiro_pdf import gerar_roteiro, nome_do_arquivo
from config.cors import parse_allowed_origins
from config.settings import settings
from dados.transcricoes import normalizar_criador
from grafo.documentos import PdfInvalido, criar_embeddings, dividir_em_trechos, ler_pdf
from grafo.equipe import Servicos
from grafo.especialistas.condutor_viagem import LIMITE_MENSAGEM, conferir_fontes, criar_condutor, pedido_de_conversa, titulo_do_esboco
from grafo.especialistas.leitor_confirmacao import LIMITE_TEXTO, criar_leitor, montar_resposta, pedido_de_leitura
from grafo.especialistas.montador_viagem import MAX_DIAS, criar_montador, finalizar_plano, pedido_de_plano
from grafo.especialistas.planejador_viagens import criar_planejador, pedido_de_analise
from grafo.especialistas.sugestor_roteiro import criar_sugestor_roteiro, dias_a_sugerir, pedido_de_roteiro, propostas_de_roteiro
from grafo.memoria import abrir_banco
from grafo.midia.armazem import ArmazemSupabase
from grafo.midia.gerador import GeradorGoogle
from grafo.midia.transcritor import EXTENSOES, LIMITE_ARQUIVO, TranscritorOpenAI
from grafo.modelos import MODELOS, ModeloInvalido, validar_modelo
from grafo.orquestrador import Contexto, criar_orquestrador

load_dotenv()  # expõe ao LangChain variáveis do .env, como LANGSMITH_TRACING

log = logging.getLogger(__name__)

ID_CONVERSA = r"^[A-Za-z0-9_-]{1,100}$"
LIMITE_PDF = 20 * 1024 * 1024
LIMITE_TEXTO_EXTRAIDO = 90_000
FUSO_DA_FAMILIA = ZoneInfo("America/Sao_Paulo")


class PedidoChat(BaseModel):
    mensagem: str = Field(min_length=1, max_length=100_000)  # comporta o texto de um PDF anexado
    conversa_id: str | None = Field(default=None, pattern=ID_CONVERSA)
    modelo: str | None = None


class PedidoAnalise(BaseModel):
    tipo: Literal["revisao", "checklist", "roteiro"]


class PedidoMensagem(BaseModel):
    texto: str = Field(min_length=1, max_length=LIMITE_MENSAGEM)


class PedidoPlano(BaseModel):
    inicio: date
    fim: date


class PedidoConfirmacao(BaseModel):
    texto: str = Field(min_length=20, max_length=LIMITE_TEXTO)


def thread_de(usuario: Usuario, conversa_id: str) -> dict:
    """A memória de cada conversa é guardada sob o id do usuário: ninguém alcança a conversa de outro."""
    return {"configurable": {"thread_id": f"{usuario.id}:{conversa_id}"}, "metadata": {"usuario_id": usuario.id}}


def _evento(nome: str, **dados) -> dict:
    return {"event": nome, "data": json.dumps(dados, ensure_ascii=False, default=str)}


async def _eventos_chat(grafo, limitador: LimitadorUso, usuario: Usuario, pedido: PedidoChat, conversa_id: str, modelo: str):
    try:
        yield _evento("inicio", conversa_id=conversa_id, modelo=modelo)
        async for namespace, modo, dado in grafo.astream(
            {"messages": [HumanMessage(pedido.mensagem)]},
            thread_de(usuario, conversa_id),
            context=Contexto(usuario_id=usuario.id, modelo=modelo, token=usuario.token),
            stream_mode=["messages", "custom"],
            subgraphs=True,
        ):
            if modo == "custom":
                yield _evento(dado.pop("tipo"), **dado)
                continue
            mensagem, meta = dado
            if namespace == () and meta.get("langgraph_node") == "model" and isinstance(mensagem, AIMessage) and mensagem.text:
                yield _evento("texto", conteudo=mensagem.text)
        yield _evento("fim", conversa_id=conversa_id)
    except Exception:
        log.exception("Erro na conversa %s", conversa_id)
        yield _evento("erro", mensagem="Ocorreu um erro ao processar a mensagem.")
    finally:
        limitador.finalizar(usuario.id)


async def _eventos_analise(agente, viagens, limitador: LimitadorDiario, usuario: Usuario, tipo: str, viagem_id: str, viagem: dict):
    """Avisa cada busca do Planejador (mantém a conexão viva pelo proxy), grava as propostas novas como pendentes e as entrega no fim."""
    try:
        yield _evento("inicio", tipo=tipo)
        hoje = datetime.now(FUSO_DA_FAMILIA).date()
        analise = None
        pedido = pedido_de_roteiro(viagem, hoje) if tipo == "roteiro" else pedido_de_analise(tipo, viagem, hoje)
        async for passo in agente.astream({"messages": [HumanMessage(pedido)]}, {"recursion_limit": 40}, stream_mode="updates"):
            for saida in passo.values():
                if not isinstance(saida, dict):
                    continue
                for mensagem in saida.get("messages") or []:
                    for chamada in getattr(mensagem, "tool_calls", None) or []:
                        if chamada["name"] == "busca_rapida":
                            yield _evento("busca", consulta=chamada["args"].get("consulta", ""))
                if saida.get("structured_response") is not None:
                    analise = saida["structured_response"]
        if analise is None:
            raise RuntimeError("O Planejador terminou sem devolver a análise")
        if tipo == "roteiro":
            itens = propostas_de_roteiro(analise, viagem)
        else:
            itens = [{**item.model_dump(mode="json"), "tipo": "tarefa"} for item in analise.itens]
        gravadas = await viagens.gravar_propostas(usuario.claims, viagem_id, tipo, itens)
        yield _evento("resultado", resumo=analise.resumo, itens=gravadas, repetidas=len(itens) - len(gravadas))
        yield _evento("fim")
    except Exception:
        log.exception("Erro na análise %s", tipo)
        yield _evento("erro", mensagem="Não foi possível concluir a análise.")
    finally:
        limitador.finalizar(usuario.id)


async def _eventos_conversa(agente, viagens, limitador: LimitadorDiario, usuario: Usuario, rascunho_id: str, conversa: dict, texto: str):
    """Grava a mensagem da família, avisa cada busca, grava a resposta do Condutor com o esboço novo e a devolve."""
    try:
        autor = await viagens.registrar_mensagem(usuario.claims, rascunho_id, texto)
        yield _evento("inicio", autor=autor)
        hoje = datetime.now(FUSO_DA_FAMILIA).date()
        mensagens = [*conversa["mensagens"], {"papel": "familia", "autor": autor, "texto": texto}]
        pedido = pedido_de_conversa(conversa["rascunho"], mensagens, conversa["viajantes"], conversa["passadas"], hoje)
        resultado, buscas, achados = None, [], []
        async for passo in agente.astream({"messages": [HumanMessage(pedido)]}, {"recursion_limit": 20}, stream_mode="updates"):
            for saida in passo.values():
                if not isinstance(saida, dict):
                    continue
                for mensagem in saida.get("messages") or []:
                    if isinstance(mensagem, ToolMessage) and mensagem.name == "busca_rapida":
                        achados.append(str(mensagem.content))
                    for chamada in getattr(mensagem, "tool_calls", None) or []:
                        if chamada["name"] == "busca_rapida":
                            buscas.append(chamada["args"].get("consulta", ""))
                            yield _evento("busca", consulta=buscas[-1])
                if saida.get("structured_response") is not None:
                    resultado = saida["structured_response"]
        if resultado is None:
            raise RuntimeError("O Condutor terminou sem resposta")
        conferido = conferir_fontes(resultado.esboco, achados, conversa["rascunho"].get("esboco") or {})
        esboco = conferido.model_dump(mode="json", exclude_none=True)
        titulo = titulo_do_esboco(resultado.esboco, conversa["rascunho"].get("titulo"))
        await viagens.gravar_resposta(usuario.claims, rascunho_id, resultado.resposta, resultado.etapa, esboco, titulo, buscas)
        yield _evento("resultado", resposta=resultado.resposta, etapa=resultado.etapa, esboco=esboco, titulo=titulo)
        yield _evento("fim")
    except Exception:
        log.exception("Erro na conversa do rascunho %s", rascunho_id)
        yield _evento("erro", mensagem="Não foi possível responder agora. Tente de novo.")
    finally:
        limitador.finalizar(usuario.id)


async def _eventos_plano(agente, viagens, limitador: LimitadorDiario, usuario: Usuario, rascunho_id: str, conversa: dict, inicio: date, fim: date):
    """Monta o plano completo a partir do esboço e o guarda no rascunho (esboco.plano). A viagem só nasce no portal, com Criar viagem."""
    try:
        yield _evento("inicio")
        hoje = datetime.now(FUSO_DA_FAMILIA).date()
        esboco = conversa["rascunho"].get("esboco") or {}
        pedido = pedido_de_plano(esboco, inicio, fim, conversa["viajantes"], conversa["passadas"], hoje)
        plano, achados = None, []
        async for passo in agente.astream({"messages": [HumanMessage(pedido)]}, {"recursion_limit": 30}, stream_mode="updates"):
            for saida in passo.values():
                if not isinstance(saida, dict):
                    continue
                for mensagem in saida.get("messages") or []:
                    if isinstance(mensagem, ToolMessage) and mensagem.name == "busca_rapida":
                        achados.append(str(mensagem.content))
                    for chamada in getattr(mensagem, "tool_calls", None) or []:
                        if chamada["name"] == "busca_rapida":
                            yield _evento("busca", consulta=chamada["args"].get("consulta", ""))
                if saida.get("structured_response") is not None:
                    plano = saida["structured_response"]
        if plano is None:
            raise RuntimeError("O Montador terminou sem plano")
        pronto = finalizar_plano(plano, inicio, fim, achados, hoje)
        await viagens.gravar_esboco(usuario.claims, rascunho_id, {**esboco, "inicio": inicio.isoformat(), "fim": fim.isoformat(), "plano": pronto})
        yield _evento("resultado", plano=pronto)
        yield _evento("fim")
    except Exception:
        log.exception("Erro ao montar o plano do rascunho %s", rascunho_id)
        yield _evento("erro", mensagem="Não foi possível montar o plano agora. Tente de novo.")
    finally:
        limitador.finalizar(usuario.id)


async def _sem_dias_a_sugerir():
    yield _evento("inicio", tipo="roteiro")
    yield _evento("resultado", resumo="Todos os dias da viagem já têm roteiro montado; não há dia vazio para sugerir.", itens=[], repetidas=0)
    yield _evento("fim")


async def _ler_upload(arquivo: UploadFile, limite: int) -> bytes:
    conteudo = await arquivo.read(limite + 1)
    if len(conteudo) > limite:
        raise HTTPException(status_code=413, detail=f"Arquivo maior que {limite // (1024 * 1024)} MB.")
    return conteudo


def _paginas_do_pdf(conteudo: bytes) -> list[str]:
    try:
        paginas = ler_pdf(conteudo)
    except PdfInvalido as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not any(paginas):
        raise HTTPException(status_code=422, detail="O PDF não tem texto extraível (pode ser digitalizado como imagem).")
    return paginas


def criar_app(
    grafo=None,
    conversas=None,
    verificador: VerificadorToken | None = None,
    limitador: LimitadorUso | None = None,
    documentos=None,
    embeddings=None,
    midias=None,
    armazem=None,
    transcricoes=None,
    transcritor=None,
    viagens=None,
    planejador=None,
    limitador_viagens: LimitadorDiario | None = None,
    leitor_confirmacao=None,
    sugestor_roteiro=None,
    condutor=None,
    montador=None,
    limitador_conversas: LimitadorDiario | None = None,
    limitador_mensagens: LimitadorDiario | None = None,
    buscador_capa=None,
) -> FastAPI:
    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        app.state.verificador = verificador or VerificadorToken(settings.SUPABASE_URL)
        app.state.limitador = limitador or LimitadorUso()
        app.state.limitador_viagens = limitador_viagens or LimitadorDiario(settings.VIAGENS_LIMITE_DIARIO)
        app.state.limitador_conversas = limitador_conversas or LimitadorDiario(settings.VIAGENS_CONVERSAS_DIA, rotulo="conversas novas")
        app.state.limitador_mensagens = limitador_mensagens or LimitadorDiario(settings.VIAGENS_MENSAGENS_DIA, rotulo="mensagens")
        estado = app.state
        estado.buscador_capa = buscador_capa or BuscadorCapa()
        if grafo is not None:  # testes: usam só as peças injetadas, sem clientes de serviços reais
            estado.grafo, estado.conversas, estado.documentos, estado.midias, estado.transcricoes = grafo, conversas, documentos, midias, transcricoes
            estado.embeddings, estado.transcritor, estado.armazem = embeddings, transcritor, armazem
            estado.viagens, estado.planejador, estado.leitor_confirmacao = viagens, planejador, leitor_confirmacao
            estado.sugestor_roteiro, estado.condutor, estado.montador = sugestor_roteiro, condutor, montador
            yield
            return
        estado.embeddings = embeddings or criar_embeddings()
        estado.transcritor = transcritor or TranscritorOpenAI()
        estado.armazem = armazem or ArmazemSupabase(settings.SUPABASE_URL, settings.SUPABASE_KEY)
        async with abrir_banco(settings.SUPABASE_DB_URL) as banco:
            servicos = Servicos(
                transcricoes=banco.transcricoes,
                documentos=banco.documentos,
                embeddings=estado.embeddings,
                midias=banco.midias,
                armazem=estado.armazem,
                gerador=GeradorGoogle(settings.GOOGLE_API_KEY) if settings.GOOGLE_API_KEY else None,
            )
            estado.grafo = criar_orquestrador(checkpointer=banco.memoria, servicos=servicos)
            estado.conversas, estado.documentos, estado.midias, estado.transcricoes = banco.conversas, banco.documentos, banco.midias, banco.transcricoes
            estado.viagens, estado.planejador = banco.viagens, planejador or criar_planejador()
            estado.leitor_confirmacao = leitor_confirmacao or criar_leitor()
            estado.sugestor_roteiro = sugestor_roteiro or criar_sugestor_roteiro()
            estado.condutor = condutor or criar_condutor()
            estado.montador = montador or criar_montador()
            yield

    app = FastAPI(title="Multiagentes (LangGraph)", lifespan=ciclo_de_vida)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[*parse_allowed_origins(settings.CORS_ORIGINS), settings.VIAGENS_ORIGEM],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health")
    async def saude():
        # VERSAO vem da imagem Docker (commit que a gerou); o deploy confere que a versão nova está no ar
        return {"status": "ok", "versao": os.environ.get("VERSAO", "local")}

    @app.get("/v2/modelos")
    async def modelos(usuario: Usuario = Depends(usuario_atual)):
        return {"padrao": settings.ORCHESTRATOR_MODEL_ID, "modelos": list(MODELOS)}

    @app.post("/v2/chat")
    async def chat(pedido: PedidoChat, request: Request, usuario: Usuario = Depends(usuario_atual)):
        modelo = pedido.modelo or settings.ORCHESTRATOR_MODEL_ID
        try:
            validar_modelo(modelo)
        except ModeloInvalido as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        limitador: LimitadorUso = request.app.state.limitador
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        conversa_id = pedido.conversa_id or str(uuid4())
        try:
            await request.app.state.conversas.registrar(usuario.id, conversa_id, pedido.mensagem)
        except Exception:
            limitador.finalizar(usuario.id)
            raise
        return EventSourceResponse(_eventos_chat(request.app.state.grafo, limitador, usuario, pedido, conversa_id, modelo))

    @app.get("/v2/conversas")
    async def listar_conversas(request: Request, usuario: Usuario = Depends(usuario_atual)):
        return {"conversas": await request.app.state.conversas.listar(usuario.id)}

    @app.get("/v2/conversas/{conversa_id}")
    async def conversa(conversa_id: str, request: Request, usuario: Usuario = Depends(usuario_atual)):
        if not await request.app.state.conversas.existe(usuario.id, conversa_id):
            raise HTTPException(status_code=404, detail="Conversa não encontrada")
        estado = await request.app.state.grafo.aget_state(thread_de(usuario, conversa_id))
        mensagens = estado.values.get("messages", []) if estado.values else []
        historico = [{"papel": "usuario" if m.type == "human" else "assistente", "conteudo": m.text} for m in mensagens if m.type in ("human", "ai") and m.text]
        return {"conversa_id": conversa_id, "mensagens": historico}

    @app.delete("/v2/conversas/{conversa_id}", status_code=204)
    async def apagar_conversa(conversa_id: str, request: Request, usuario: Usuario = Depends(usuario_atual)):
        if not await request.app.state.conversas.apagar(usuario.id, conversa_id):
            raise HTTPException(status_code=404, detail="Conversa não encontrada")
        await request.app.state.grafo.checkpointer.adelete_thread(f"{usuario.id}:{conversa_id}")
        return Response(status_code=204)

    @app.get("/v2/documentos")
    async def listar_documentos(request: Request, usuario: Usuario = Depends(usuario_atual)):
        return {"documentos": await request.app.state.documentos.listar(usuario.id)}

    @app.post("/v2/documentos", status_code=201)
    async def indexar_documento(request: Request, arquivo: UploadFile = File(...), usuario: Usuario = Depends(usuario_atual)):
        """Indexa um PDF na base do usuário, para o Agente de PDF consultar."""
        paginas = _paginas_do_pdf(await _ler_upload(arquivo, LIMITE_PDF))
        trechos = dividir_em_trechos(paginas)
        vetores = await request.app.state.embeddings.aembed_documents([texto for _, texto in trechos])
        nome = (arquivo.filename or "documento.pdf")[:200]
        documento_id = await request.app.state.documentos.adicionar(usuario.id, nome, len(paginas), [(p, t, v) for (p, t), v in zip(trechos, vetores, strict=True)])
        return {"documento_id": documento_id, "nome": nome, "paginas": len(paginas), "trechos": len(trechos)}

    @app.post("/v2/documentos/extrair")
    async def extrair_texto(arquivo: UploadFile = File(...), usuario: Usuario = Depends(usuario_atual)):
        """Só extrai o texto do PDF (para anexar a uma mensagem), sem indexar."""
        texto = "\n\n".join(_paginas_do_pdf(await _ler_upload(arquivo, LIMITE_PDF)))
        truncado = len(texto) > LIMITE_TEXTO_EXTRAIDO
        return {"nome": arquivo.filename, "texto": texto[:LIMITE_TEXTO_EXTRAIDO], "truncado": truncado}

    @app.delete("/v2/documentos/{documento_id}", status_code=204)
    async def apagar_documento(documento_id: str, request: Request, usuario: Usuario = Depends(usuario_atual)):
        if not await request.app.state.documentos.apagar(usuario.id, documento_id):
            raise HTTPException(status_code=404, detail="Documento não encontrado")
        return Response(status_code=204)

    @app.get("/v2/midia")
    async def listar_midia(request: Request, usuario: Usuario = Depends(usuario_atual)):
        """Imagens e vídeos do usuário, com links assinados válidos por 7 dias."""
        itens = await request.app.state.midias.listar(usuario.id)
        links = await request.app.state.armazem.links(usuario.token, [m["caminho"] for m in itens if m["caminho"]])
        return {"midias": [{k: v for k, v in {**m, "url": links.get(m["caminho"])}.items() if k not in ("caminho", "operacao")} for m in itens]}

    @app.get("/v2/transcricoes")
    async def listar_criadores(request: Request, usuario: Usuario = Depends(usuario_atual)):
        return {"criadores": await request.app.state.transcricoes.criadores(usuario.id)}

    @app.post("/v2/transcricoes", status_code=201)
    async def transcrever_video(request: Request, criador: str = Form(..., min_length=1, max_length=100), arquivo: UploadFile = File(...), usuario: Usuario = Depends(usuario_atual)):
        """Transcreve um vídeo de criador e guarda só o texto na base de roteiros do Copywriter. O vídeo é descartado."""
        nome = arquivo.filename or "video.mp4"
        if not nome.lower().endswith(EXTENSOES):
            raise HTTPException(status_code=400, detail=f"Formato não aceito. Use: {', '.join(EXTENSOES)}.")
        conteudo = await _ler_upload(arquivo, LIMITE_ARQUIVO)
        try:
            texto = await request.app.state.transcritor.transcrever(nome, conteudo)
        except Exception as e:
            log.exception("Falha na transcrição")
            raise HTTPException(status_code=502, detail="Não foi possível transcrever o arquivo.") from e
        if not texto:
            raise HTTPException(status_code=422, detail="Nenhuma fala encontrada no arquivo.")
        await request.app.state.transcricoes.adicionar(usuario.id, criador, nome, texto)
        return {"criador": normalizar_criador(criador), "video": nome, "caracteres": len(texto)}

    @app.get("/v2/viagens/capa")
    async def capa_sugerida(destino: str = Query(..., min_length=2, max_length=200), usuario: Usuario = Depends(usuario_viagens), request: Request = None):
        """Foto de capa sugerida para um destino (foto de abertura do artigo da Wikipédia). Não grava nada."""
        achou = await request.app.state.buscador_capa.sugerir(destino)
        if not achou:
            raise HTTPException(status_code=404, detail="Nenhuma foto encontrada para esse destino.")
        return achou

    @app.post("/v2/viagens/{viagem_id}/analise")
    async def analisar_viagem(viagem_id: UUID, pedido: PedidoAnalise, request: Request, usuario: Usuario = Depends(usuario_viagens)):
        """Revisão, checklist ou sugestão de roteiro pelo Planejador de Viagens. Grava propostas pendentes; a viagem só muda se a família aceitar."""
        viagem = await request.app.state.viagens.carregar(usuario.claims, str(viagem_id))
        if viagem is None:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        if pedido.tipo == "roteiro" and not dias_a_sugerir(viagem):
            return EventSourceResponse(_sem_dias_a_sugerir())  # nada a pedir ao modelo: não gasta chamada nem limite
        limitador: LimitadorDiario = request.app.state.limitador_viagens
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        estado = request.app.state
        agente = estado.sugestor_roteiro if pedido.tipo == "roteiro" else estado.planejador
        return EventSourceResponse(_eventos_analise(agente, estado.viagens, limitador, usuario, pedido.tipo, str(viagem_id), viagem))

    @app.post("/v2/viagens/{viagem_id}/confirmacao")
    async def ler_confirmacao(viagem_id: UUID, pedido: PedidoConfirmacao, request: Request, usuario: Usuario = Depends(usuario_viagens)):
        """Lê o texto colado de uma confirmação de reserva e devolve os dados para o portal revisar. Não grava nada."""
        estado = request.app.state
        viagem = await estado.viagens.carregar_confirmacao(usuario.claims, str(viagem_id))
        if viagem is None:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        limitador: LimitadorDiario = estado.limitador_viagens
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        try:
            leitura = await estado.leitor_confirmacao.ainvoke(pedido_de_leitura(pedido.texto, viagem))
        except Exception as e:
            log.exception("Erro ao ler confirmação")
            raise HTTPException(status_code=502, detail="Não foi possível ler a confirmação. Tente de novo.") from e
        finally:
            limitador.finalizar(usuario.id)
        return montar_resposta(leitura, viagem)

    @app.post("/v2/viagens/rascunhos", status_code=201)
    async def criar_rascunho(request: Request, usuario: Usuario = Depends(usuario_viagens)):
        """Abre um rascunho de viagem nova (montagem guiada), compartilhado com a família. Conta no limite de conversas novas."""
        limitador: LimitadorDiario = request.app.state.limitador_conversas
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        finally:
            limitador.finalizar(usuario.id)
        return await request.app.state.viagens.criar_rascunho(usuario.claims)

    @app.post("/v2/viagens/rascunhos/{rascunho_id}/mensagens")
    async def conversar(rascunho_id: UUID, pedido: PedidoMensagem, request: Request, usuario: Usuario = Depends(usuario_viagens)):
        """Uma mensagem da família ao Condutor. Responde em streaming e grava a conversa e o esboço novo no rascunho."""
        estado = request.app.state
        hoje = datetime.now(FUSO_DA_FAMILIA).date()
        conversa = await estado.viagens.carregar_conversa(usuario.claims, str(rascunho_id), hoje)
        if conversa is None:
            raise HTTPException(status_code=404, detail="Rascunho não encontrado")
        if conversa["rascunho"].get("situacao") != "aberto":
            raise HTTPException(status_code=409, detail="Este rascunho já foi fechado.")
        if sum(m["papel"] == "familia" for m in conversa["mensagens"]) >= settings.VIAGENS_MENSAGENS_RASCUNHO:
            raise HTTPException(status_code=429, detail=f"Este rascunho chegou ao limite de {settings.VIAGENS_MENSAGENS_RASCUNHO} mensagens.")
        limitador: LimitadorDiario = estado.limitador_mensagens
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        return EventSourceResponse(_eventos_conversa(estado.condutor, estado.viagens, limitador, usuario, str(rascunho_id), conversa, pedido.texto.strip()))

    @app.post("/v2/viagens/rascunhos/{rascunho_id}/plano")
    async def montar_plano(rascunho_id: UUID, pedido: PedidoPlano, request: Request, usuario: Usuario = Depends(usuario_viagens)):
        """Plano completo (roteiro, tarefas com documentos primeiro, reservas e custos) a partir do esboço, para revisar no portal."""
        if pedido.fim < pedido.inicio or (pedido.fim - pedido.inicio).days >= MAX_DIAS:
            raise HTTPException(status_code=422, detail=f"Datas inválidas: o fim vem depois do início e a viagem tem até {MAX_DIAS} dias.")
        estado = request.app.state
        conversa = await estado.viagens.carregar_conversa(usuario.claims, str(rascunho_id), datetime.now(FUSO_DA_FAMILIA).date())
        if conversa is None:
            raise HTTPException(status_code=404, detail="Rascunho não encontrado")
        if conversa["rascunho"].get("situacao") != "aberto":
            raise HTTPException(status_code=409, detail="Este rascunho já foi fechado.")
        if not (conversa["rascunho"].get("esboco") or {}).get("destino"):
            raise HTTPException(status_code=409, detail="Escolha o destino na conversa antes de montar o plano.")
        limitador: LimitadorDiario = estado.limitador_viagens
        try:
            limitador.iniciar(usuario.id)
        except LimiteExcedido as e:
            raise HTTPException(status_code=429, detail=str(e)) from e
        return EventSourceResponse(_eventos_plano(estado.montador, estado.viagens, limitador, usuario, str(rascunho_id), conversa, pedido.inicio, pedido.fim))

    @app.get("/v2/viagens/{viagem_id}/roteiro.pdf")
    async def roteiro_pdf(viagem_id: UUID, request: Request, dia: date | None = Query(default=None), usuario: Usuario = Depends(leitor_viagens)):
        """Roteiro em PDF (inteiro, ou só `dia`), com códigos e contatos das reservas. Serve ao portal e à conta de leitura do Hermes."""
        viagem = await request.app.state.viagens.carregar_roteiro(usuario.claims, str(viagem_id))
        if viagem is None:
            raise HTTPException(status_code=404, detail="Viagem não encontrada")
        try:
            pdf = gerar_roteiro(viagem, dia, agora=datetime.now(FUSO_DA_FAMILIA))
        except KeyError as e:
            raise HTTPException(status_code=404, detail="Esse dia não está no roteiro da viagem") from e
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{nome_do_arquivo(viagem, dia)}"', "Cache-Control": "no-store"},
        )

    return app


app = criar_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host="127.0.0.1", port=8000)
