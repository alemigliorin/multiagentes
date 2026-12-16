'use client'

import { FC, useMemo } from 'react'

import { useStore } from '@/store'
import useConversa from '@/hooks/useConversa'

import SessionItem from './SessionItem'
import SessionBlankState from './SessionBlankState'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'

const SkeletonList: FC<{ skeletonCount: number }> = ({ skeletonCount }) =>
  Array.from({ length: skeletonCount }, (_, idx) => (
    <Skeleton
      key={idx}
      className={cn(
        'mb-1 h-11 rounded-lg px-3 py-2',
        idx > 0 && 'bg-background-secondary'
      )}
    />
  ))

const Sessions = () => {
  const { conversas, activeFolderId, sessionFolders, searchQuery } = useStore()
  const { conversaId } = useConversa()

  const filtradas = useMemo(() => {
    let resultado = conversas || []
    if (activeFolderId !== null)
      resultado = resultado.filter(
        (c) => sessionFolders[c.conversa_id] === activeFolderId
      )
    const busca = searchQuery.toLowerCase().trim()
    if (busca)
      resultado = resultado.filter((c) =>
        c.titulo.toLowerCase().includes(busca)
      )
    return resultado
  }, [conversas, activeFolderId, sessionFolders, searchQuery])

  if (conversas === null) {
    return (
      <div className="w-full">
        <SkeletonList skeletonCount={5} />
      </div>
    )
  }

  return (
    <div className="h-[calc(100vh-345px)] w-full overflow-y-auto font-geist [&::-webkit-scrollbar]:w-1">
      {filtradas.length === 0 ? (
        <SessionBlankState filtrando={conversas.length > 0} />
      ) : (
        <div className="flex flex-col gap-y-1 pr-1">
          {filtradas.map((conversa) => (
            <SessionItem
              key={conversa.conversa_id}
              conversa={conversa}
              isSelected={conversaId === conversa.conversa_id}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export default Sessions
