'use client'
import Sidebar from '@/components/chat/Sidebar/Sidebar'
import { ChatArea } from '@/components/chat/ChatArea'
import { Suspense } from 'react'

export default function Home() {
  return (
    <Suspense
      fallback={
        <div className="flex h-screen items-center justify-center bg-background text-muted">
          Carregando...
        </div>
      }
    >
      <div className="flex h-screen bg-background">
        <Sidebar />
        <ChatArea />
      </div>
    </Suspense>
  )
}
