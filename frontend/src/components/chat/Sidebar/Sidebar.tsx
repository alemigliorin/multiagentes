'use client'

import { Button } from '@/components/ui/button'
import useConversa from '@/hooks/useConversa'
import { useStore } from '@/store'
import { motion, AnimatePresence } from 'framer-motion'
import React, { useState, useEffect, useRef, useSyncExternalStore } from 'react'
import {
  PanelLeftClose,
  PanelLeft,
  Plus,
  Sun,
  Moon,
  ChevronDown,
  Power
} from 'lucide-react'
import { useTheme } from 'next-themes'
import SearchBar from './SearchBar'
import ProjectFolders from './ProjectFolders'
import ExpertsList from './ExpertsList'
import Sessions from './Sessions'
import ModelSelector from './ModelSelector'

const SidebarHeader = () => (
  <div className="flex items-center gap-2.5 px-1">
    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-sm font-bold text-white">
      M
    </div>
    <span className="text-sm font-semibold tracking-tight text-foreground">
      Migliorin-Labs
    </span>
  </div>
)

const Sidebar = () => {
  const [isCollapsed, setIsCollapsed] = useState(false)
  const [isChatsCollapsed, setIsChatsCollapsed] = useState(false)
  const prevCollapsedRef = useRef(false)
  const { conversaId, carregarConversas, abrir, nova } = useConversa()
  const { messages, hydrated } = useStore()
  const { theme, setTheme } = useTheme()
  // true só no navegador: evita diferença entre o HTML do servidor e o do cliente (tema)
  const isMounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false
  )

  // Ao abrir a página: lista as conversas e, se a URL já indica uma, carrega o histórico dela
  useEffect(() => {
    if (!hydrated) return
    carregarConversas()
    if (conversaId) abrir(conversaId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hydrated])

  const handleNewChat = () => nova()

  const handleModelSelectorOpenChange = (open: boolean) => {
    if (open) {
      prevCollapsedRef.current = isCollapsed
      setIsCollapsed(true)
    } else {
      setIsCollapsed(prevCollapsedRef.current)
    }
  }

  return (
    <div className="flex h-screen">
      {/* Vertical Icon Navigation */}
      <div className="flex h-full w-12 shrink-0 flex-col items-center justify-between border-r border-sidebar-border bg-sidebar-bg py-3">
        <div className="flex flex-col items-center gap-1">
          <ModelSelector onOpenChange={handleModelSelectorOpenChange} />
          {isMounted && (
            <button
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground"
              title="Alternar tema"
            >
              {theme === 'dark' ? (
                <Sun className="h-[18px] w-[18px]" />
              ) : (
                <Moon className="h-[18px] w-[18px]" />
              )}
            </button>
          )}
        </div>
        <button
          onClick={async () => {
            const { logout } = await import('@/app/login/actions')
            await logout()
          }}
          className="flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground"
          title="Sair (Logout)"
        >
          <Power className="h-[18px] w-[18px]" />
        </button>
      </div>

      {/* Main Sidebar Panel */}
      <motion.aside
        className="relative flex h-screen shrink-0 flex-col overflow-hidden border-r border-sidebar-border bg-sidebar-bg"
        initial={{ width: '15rem' }}
        animate={{ width: isCollapsed ? '0rem' : '15rem' }}
        transition={{ type: 'spring', stiffness: 300, damping: 30 }}
      >
        <motion.div
          className="flex h-full w-60 flex-col gap-4 overflow-y-auto px-3 py-3"
          animate={{ opacity: isCollapsed ? 0 : 1 }}
          transition={{ duration: 0.2 }}
          style={{ pointerEvents: isCollapsed ? 'none' : 'auto' }}
        >
          {/* Header */}
          <div className="flex items-center justify-between">
            <SidebarHeader />
            <button
              onClick={() => setIsCollapsed(true)}
              className="flex h-7 w-7 items-center justify-center rounded-md text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          </div>

          {/* Search */}
          <SearchBar />

          {/* New Chat */}
          <Button
            onClick={handleNewChat}
            disabled={messages.length === 0}
            className="hover:bg-brand/90 h-9 w-full rounded-lg bg-brand text-sm font-medium text-white shadow-sm transition-all"
          >
            <Plus className="mr-1.5 h-4 w-4" />
            Novo Chat
          </Button>

          {/* Project Folders */}
          <ProjectFolders />

          {/* Divider */}
          <div className="h-px bg-border" />

          {/* Experts */}
          <ExpertsList />

          {/* Divider */}
          <div className="h-px bg-border" />

          {/* Chat History */}
          <div className="flex flex-col gap-0.5">
            <button
              onClick={() => setIsChatsCollapsed(!isChatsCollapsed)}
              className="group mb-1 flex w-full cursor-pointer items-center justify-between px-1"
            >
              <span className="text-xs font-semibold uppercase tracking-wider text-muted transition-colors group-hover:text-foreground">
                Chats
              </span>
              <motion.div
                animate={{ rotate: isChatsCollapsed ? -90 : 0 }}
                transition={{ duration: 0.2 }}
                className="text-muted transition-colors group-hover:text-foreground"
              >
                <ChevronDown className="h-4 w-4" />
              </motion.div>
            </button>
            <motion.div
              animate={{
                height: isChatsCollapsed ? 0 : 'auto',
                opacity: isChatsCollapsed ? 0 : 1
              }}
              transition={{ duration: 0.2 }}
              className="flex flex-col gap-0.5 overflow-hidden"
            >
              <Sessions />
            </motion.div>
          </div>
        </motion.div>
      </motion.aside>

      {/* Collapse toggle (shown when collapsed) */}
      <AnimatePresence>
        {isCollapsed && (
          <motion.button
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setIsCollapsed(false)}
            className="absolute left-14 top-3 z-10 flex h-7 w-7 items-center justify-center rounded-md text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground"
          >
            <PanelLeft className="h-4 w-4" />
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  )
}

export default Sidebar
