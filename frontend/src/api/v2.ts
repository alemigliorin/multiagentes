import { createClient } from '@/utils/supabase/client'
import type {
  Conversa,
  Documento,
  EventoChat,
  Mensagem,
  Midia
} from '@/types/v2'

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

export class ErroApi extends Error {
  constructor(
    public status: number,
    mensagem: string
  ) {
    super(mensagem)
  }
}

async function cabecalhos(): Promise<Record<string, string>> {
  const {
    data: { session }
  } = await createClient().auth.getSession()
  if (!session) throw new ErroApi(401, 'Sessão expirada. Entre de novo.')
  return { Authorization: `Bearer ${session.access_token}` }
}

async function lerErro(resposta: Response): Promise<ErroApi> {
  let detalhe = resposta.statusText
  try {
    const corpo = await resposta.json()
    if (typeof corpo.detail === 'string') detalhe = corpo.detail
    else if (Array.isArray(corpo.detail))
      detalhe = corpo.detail.map((d: { msg: string }) => d.msg).join('; ')
  } catch {
    // corpo sem JSON: fica o statusText
  }
  return new ErroApi(resposta.status, detalhe || `Erro ${resposta.status}`)
}

/**
 * Chama a API com o token da sessão. Num 403, renova a sessão e tenta mais uma vez: a permissão de
 * acesso (app_metadata) vai dentro do token, e um token emitido antes de ela ser dada ainda não a traz.
 */
async function enviar(
  caminho: string,
  init: RequestInit = {}
): Promise<Response> {
  const tentar = async () =>
    fetch(`${API_URL}${caminho}`, {
      ...init,
      headers: { ...(await cabecalhos()), ...(init.headers || {}) }
    })
  const resposta = await tentar()
  if (resposta.status !== 403) return resposta
  const { error } = await createClient().auth.refreshSession()
  return error ? resposta : tentar()
}

async function pedir<T>(caminho: string, init: RequestInit = {}): Promise<T> {
  const resposta = await enviar(caminho, init)
  if (!resposta.ok) throw await lerErro(resposta)
  return (resposta.status === 204 ? undefined : await resposta.json()) as T
}

function comArquivo(campos: Record<string, string | File>): FormData {
  const dados = new FormData()
  Object.entries(campos).forEach(([nome, valor]) => dados.append(nome, valor))
  return dados
}

export const api = {
  modelos: () => pedir<{ padrao: string; modelos: string[] }>('/v2/modelos'),

  conversas: async () =>
    (await pedir<{ conversas: Conversa[] }>('/v2/conversas')).conversas,
  conversa: async (id: string) =>
    (
      await pedir<{ mensagens: Mensagem[] }>(
        `/v2/conversas/${encodeURIComponent(id)}`
      )
    ).mensagens,
  apagarConversa: (id: string) =>
    pedir<void>(`/v2/conversas/${encodeURIComponent(id)}`, {
      method: 'DELETE'
    }),

  documentos: async () =>
    (await pedir<{ documentos: Documento[] }>('/v2/documentos')).documentos,
  indexarPdf: (arquivo: File) =>
    pedir<{ nome: string; paginas: number; trechos: number }>(
      '/v2/documentos',
      {
        method: 'POST',
        body: comArquivo({ arquivo })
      }
    ),
  extrairPdf: (arquivo: File) =>
    pedir<{ nome: string; texto: string; truncado: boolean }>(
      '/v2/documentos/extrair',
      {
        method: 'POST',
        body: comArquivo({ arquivo })
      }
    ),
  apagarDocumento: (id: string) =>
    pedir<void>(`/v2/documentos/${encodeURIComponent(id)}`, {
      method: 'DELETE'
    }),

  midias: async () => (await pedir<{ midias: Midia[] }>('/v2/midia')).midias,
  transcrever: (criador: string, arquivo: File) =>
    pedir<{ criador: string; caracteres: number }>('/v2/transcricoes', {
      method: 'POST',
      body: comArquivo({ criador, arquivo })
    })
}

/** Envia a mensagem e repassa cada evento SSE da resposta. EventSource não envia cabeçalhos, por isso o fetch. */
export async function conversar(
  pedido: { mensagem: string; conversa_id?: string; modelo?: string },
  aoReceber: (evento: EventoChat) => void,
  sinal?: AbortSignal
): Promise<void> {
  const resposta = await enviar('/v2/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream'
    },
    body: JSON.stringify(pedido),
    signal: sinal
  })
  if (!resposta.ok || !resposta.body) throw await lerErro(resposta)

  const leitor = resposta.body.pipeThrough(new TextDecoderStream()).getReader()
  let pendente = ''
  for (;;) {
    const { value, done } = await leitor.read()
    if (done) break
    pendente = (pendente + value).replace(/\r\n/g, '\n') // o \r\n pode chegar partido entre dois pedaços
    let fim
    while ((fim = pendente.indexOf('\n\n')) >= 0) {
      const bloco = pendente.slice(0, fim)
      pendente = pendente.slice(fim + 2)
      const evento = bloco.match(/^event: ?(.*)$/m)?.[1]
      const dados = bloco
        .split('\n')
        .filter((linha) => linha.startsWith('data:'))
        .map((linha) => linha.replace(/^data: ?/, ''))
        .join('\n')
      if (evento && dados)
        aoReceber({ tipo: evento, ...JSON.parse(dados) } as EventoChat)
    }
  }
}
