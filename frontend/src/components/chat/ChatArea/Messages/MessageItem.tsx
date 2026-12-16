import { memo } from 'react'

import Icon from '@/components/ui/icon'
import MarkdownRenderer from '@/components/ui/typography/MarkdownRenderer'
import type { Mensagem } from '@/types/v2'

import AgentThinkingLoader from './AgentThinkingLoader'

interface MessageProps {
  message: Mensagem
}

const ROTULOS: Record<string, string> = {
  pesquisador: 'Pesquisador',
  copywriter: 'Copywriter',
  juridico: 'Jurídico',
  criador_experts: 'Criador de Experts',
  agente_pdf: 'Agente de PDF',
  criador_midia: 'Criador de Mídia'
}

const Delegacoes = ({ message }: MessageProps) =>
  message.delegacoes && message.delegacoes.length > 0 ? (
    <div className="flex flex-wrap gap-2">
      {message.delegacoes.map((d, i) => (
        <span
          key={`${d.agente}-${i}`}
          className="text-primary/80 flex items-center gap-1.5 rounded-full bg-accent px-2.5 py-1 text-xs"
        >
          <span
            className={
              d.terminou
                ? 'h-1.5 w-1.5 rounded-full bg-green-500'
                : 'h-1.5 w-1.5 animate-pulse rounded-full bg-brand'
            }
          />
          {ROTULOS[d.agente] || d.agente}
          {!d.terminou && ' trabalhando...'}
        </span>
      ))}
    </div>
  ) : null

const AgentMessage = ({ message }: MessageProps) => (
  <div className="flex flex-row items-start gap-4 font-geist">
    <div className="flex-shrink-0">
      <Icon type="agent" size="sm" />
    </div>
    <div className="flex w-full flex-col gap-3">
      <Delegacoes message={message} />
      {message.conteudo && (
        <MarkdownRenderer>{message.conteudo}</MarkdownRenderer>
      )}
      {message.erro && (
        <p className="text-sm text-destructive">{message.erro}</p>
      )}
      {message.emAndamento && !message.conteudo && !message.erro && (
        <div className="mt-2">
          <AgentThinkingLoader />
        </div>
      )}
    </div>
  </div>
)

const UserMessage = memo(({ message }: MessageProps) => (
  <div className="flex items-start gap-4 pt-4 text-start max-md:break-words">
    <div className="flex-shrink-0">
      <Icon type="user" size="sm" />
    </div>
    <div className="text-md whitespace-pre-wrap rounded-lg font-geist text-foreground">
      {message.conteudo}
    </div>
  </div>
))

AgentMessage.displayName = 'AgentMessage'
UserMessage.displayName = 'UserMessage'
export { AgentMessage, UserMessage }
