export type Papel = 'usuario' | 'assistente'

export interface Delegacao {
  agente: string
  terminou: boolean
}

export interface Mensagem {
  papel: Papel
  conteudo: string
  delegacoes?: Delegacao[]
  erro?: string
  emAndamento?: boolean
}

export interface Conversa {
  conversa_id: string
  titulo: string
  criada_em: string
  atualizada_em: string
}

export interface Documento {
  documento_id: string
  nome: string
  paginas: number
  trechos: number
  criado_em: string
}

export interface Midia {
  midia_id: string
  tipo: 'imagem' | 'video'
  prompt: string
  estado: 'pronta' | 'processando' | 'falhou'
  erro: string | null
  url: string | null
  criada_em: string
}

export type EventoChat =
  | { tipo: 'inicio'; conversa_id: string; modelo: string }
  | { tipo: 'delegacao_inicio'; agente: string; tarefa: string }
  | { tipo: 'delegacao_fim'; agente: string }
  | { tipo: 'texto'; conteudo: string }
  | { tipo: 'erro'; mensagem: string }
  | { tipo: 'fim'; conversa_id: string }
