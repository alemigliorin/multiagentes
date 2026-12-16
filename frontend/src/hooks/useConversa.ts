import { useCallback } from 'react'
import { useQueryState } from 'nuqs'
import { toast } from 'sonner'

import { api, conversar, ErroApi } from '@/api/v2'
import { useStore } from '@/store'
import type { EventoChat, Mensagem } from '@/types/v2'

function aplicarEvento(resposta: Mensagem, evento: EventoChat): Mensagem {
  switch (evento.tipo) {
    case 'texto':
      return { ...resposta, conteudo: resposta.conteudo + evento.conteudo }
    case 'delegacao_inicio':
      return {
        ...resposta,
        delegacoes: [
          ...(resposta.delegacoes || []),
          { agente: evento.agente, terminou: false }
        ]
      }
    case 'delegacao_fim': {
      const delegacoes = [...(resposta.delegacoes || [])]
      for (let i = delegacoes.length - 1; i >= 0; i--) {
        if (delegacoes[i].agente === evento.agente && !delegacoes[i].terminou) {
          delegacoes[i] = { ...delegacoes[i], terminou: true }
          break
        }
      }
      return { ...resposta, delegacoes }
    }
    case 'erro':
      return { ...resposta, erro: evento.mensagem }
    case 'fim':
      return { ...resposta, emAndamento: false }
    default:
      return resposta
  }
}

function mensagemDeErro(erro: unknown): string {
  if (erro instanceof ErroApi) return erro.message
  if (erro instanceof TypeError) return 'Não foi possível falar com o servidor.'
  return erro instanceof Error ? erro.message : String(erro)
}

export default function useConversa() {
  const [conversaId, setConversaId] = useQueryState('conversa')
  const { setMessages, setIsStreaming, setConversas, chatInputRef } = useStore()

  const carregarConversas = useCallback(async () => {
    try {
      setConversas(await api.conversas())
    } catch (erro) {
      setConversas([])
      toast.error(`Conversas: ${mensagemDeErro(erro)}`)
    }
  }, [setConversas])

  const abrir = useCallback(
    async (id: string) => {
      setMessages([])
      try {
        setMessages(await api.conversa(id))
      } catch (erro) {
        toast.error(`Conversa: ${mensagemDeErro(erro)}`)
        setConversaId(null)
      }
    },
    [setMessages, setConversaId]
  )

  const selecionar = useCallback(
    async (id: string) => {
      await setConversaId(id)
      await abrir(id)
    },
    [setConversaId, abrir]
  )

  const nova = useCallback(() => {
    setMessages([])
    setConversaId(null)
    setTimeout(() => chatInputRef.current?.focus(), 0)
  }, [setMessages, setConversaId, chatInputRef])

  const enviar = useCallback(
    async (texto: string) => {
      const { selectedModel } = useStore.getState()
      const atualizarResposta = (mudar: (m: Mensagem) => Mensagem) =>
        setMessages((anteriores) => [
          ...anteriores.slice(0, -1),
          mudar(anteriores[anteriores.length - 1])
        ])

      setMessages((anteriores) => [
        ...anteriores,
        { papel: 'usuario', conteudo: texto },
        { papel: 'assistente', conteudo: '', emAndamento: true }
      ])
      setIsStreaming(true)
      try {
        await conversar(
          {
            mensagem: texto,
            conversa_id: conversaId || undefined,
            modelo: selectedModel || undefined
          },
          (evento) => {
            if (evento.tipo === 'inicio' && evento.conversa_id !== conversaId)
              setConversaId(evento.conversa_id)
            atualizarResposta((resposta) => aplicarEvento(resposta, evento))
          }
        )
      } catch (erro) {
        atualizarResposta((resposta) => ({
          ...resposta,
          erro: mensagemDeErro(erro)
        }))
      } finally {
        atualizarResposta((resposta) => ({ ...resposta, emAndamento: false }))
        setIsStreaming(false)
        carregarConversas()
      }
    },
    [conversaId, setConversaId, setMessages, setIsStreaming, carregarConversas]
  )

  return { conversaId, carregarConversas, abrir, selecionar, nova, enviar }
}
