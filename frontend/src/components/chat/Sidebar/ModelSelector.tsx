'use client'

import { useEffect, useState } from 'react'
import { Settings } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu'
import { api } from '@/api/v2'
import { useStore } from '@/store'

const FORNECEDORES: [string, (id: string) => boolean][] = [
  ['OpenAI', (id) => id.startsWith('gpt')],
  ['Anthropic', (id) => id.startsWith('claude')]
]

const fornecedor = (id: string) =>
  FORNECEDORES.find(([, pertence]) => pertence(id))?.[0] || 'Outros'

const rotulo = (id: string) =>
  id
    .replace(/^gpt-/, 'GPT-')
    .replace(/^claude-/, 'Claude ')
    .replace(/-(\d+)-(\d+)$/, ' $1.$2')
    .replace(/-/g, ' ')
    .replace(
      /\b(mini|nano|sonnet|haiku|opus)\b/g,
      (p) => p[0].toUpperCase() + p.slice(1)
    )

interface ModelSelectorProps {
  onOpenChange?: (open: boolean) => void
}

/** Modelo usado pelo orquestrador nas próximas mensagens; a lista vem do backend (GET /v2/modelos). */
const ModelSelector = ({ onOpenChange }: ModelSelectorProps) => {
  const { selectedModel, setSelectedModel } = useStore()
  const [modelos, setModelos] = useState<string[]>([])
  const [padrao, setPadrao] = useState('')

  useEffect(() => {
    api
      .modelos()
      .then(({ padrao, modelos }) => {
        setModelos(modelos)
        setPadrao(padrao)
        if (selectedModel && !modelos.includes(selectedModel))
          setSelectedModel('')
      })
      .catch(() => setModelos([]))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const grupos = modelos.reduce<Record<string, string[]>>((acc, id) => {
    ;(acc[fornecedor(id)] ||= []).push(id)
    return acc
  }, {})

  return (
    <DropdownMenu onOpenChange={onOpenChange}>
      <DropdownMenuTrigger asChild>
        <button
          className="flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground"
          title="Modelo do Orquestrador"
        >
          <Settings className="h-[18px] w-[18px]" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent side="right" sideOffset={8} className="w-52">
        <DropdownMenuLabel className="text-xs text-muted">
          Modelo do Orquestrador
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {modelos.length === 0 && (
          <p className="px-2 py-1.5 text-xs text-muted">
            Servidor indisponível
          </p>
        )}
        <DropdownMenuRadioGroup
          value={selectedModel || padrao}
          onValueChange={setSelectedModel}
        >
          {Object.entries(grupos).map(([nome, ids], i) => (
            <div key={nome}>
              {i > 0 && <DropdownMenuSeparator />}
              <DropdownMenuLabel className="text-xs text-muted">
                {nome}
              </DropdownMenuLabel>
              {ids.map((id) => (
                <DropdownMenuRadioItem key={id} value={id}>
                  {rotulo(id)}
                  {id === padrao && (
                    <span className="ml-1 text-[10px] text-muted">
                      (padrão)
                    </span>
                  )}
                </DropdownMenuRadioItem>
              ))}
            </div>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export default ModelSelector
