import { useState } from 'react'
import { toast } from 'sonner'

import { api } from '@/api/v2'
import Icon from '@/components/ui/icon'
import useConversa from '@/hooks/useConversa'
import { truncateText, cn } from '@/lib/utils'
import { useStore } from '@/store'
import type { Conversa } from '@/types/v2'

import { Button } from '../../../ui/button'
import DeleteSessionModal from './DeleteSessionModal'

interface SessionItemProps {
  conversa: Conversa
  isSelected: boolean
}

const SessionItem = ({ conversa, isSelected }: SessionItemProps) => {
  const { selecionar, nova } = useConversa()
  const { setConversas, isStreaming } = useStore()
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false)
  const [isDeleting, setIsDeleting] = useState(false)
  const id = conversa.conversa_id

  const handleOpen = async () => {
    if (isSelected || isStreaming) return
    await selecionar(id)
  }

  const handleDelete = async () => {
    setIsDeleting(true)
    try {
      await api.apagarConversa(id)
      setConversas((anteriores) =>
        (anteriores || []).filter((c) => c.conversa_id !== id)
      )
      if (isSelected) nova()
      toast.success('Conversa apagada')
    } catch (erro) {
      toast.error(
        `Não foi possível apagar: ${erro instanceof Error ? erro.message : String(erro)}`
      )
    } finally {
      setIsDeleteModalOpen(false)
      setIsDeleting(false)
    }
  }

  return (
    <>
      <div
        className={cn(
          'group flex h-11 w-full items-center justify-between rounded-lg px-3 py-2 transition-colors duration-200',
          isSelected
            ? 'bg-primary/10 cursor-default'
            : 'hover:bg-background-secondary/80 cursor-pointer bg-background-secondary'
        )}
        onClick={handleOpen}
        title={conversa.titulo}
      >
        <h4 className={cn('text-sm font-medium', isSelected && 'text-primary')}>
          {truncateText(conversa.titulo, 20)}
        </h4>
        <Button
          variant="ghost"
          size="icon"
          className="transform opacity-0 transition-all duration-200 ease-in-out group-hover:opacity-100"
          onClick={(e) => {
            e.stopPropagation()
            setIsDeleteModalOpen(true)
          }}
        >
          <Icon type="trash" size="xs" />
        </Button>
      </div>
      <DeleteSessionModal
        isOpen={isDeleteModalOpen}
        onClose={() => setIsDeleteModalOpen(false)}
        onDelete={handleDelete}
        isDeleting={isDeleting}
      />
    </>
  )
}

export default SessionItem
