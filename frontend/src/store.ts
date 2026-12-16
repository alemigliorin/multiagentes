import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'

import type { Conversa, Mensagem } from '@/types/v2'

export interface ProjectFolder {
  id: string
  name: string
  color: string
}

interface Store {
  hydrated: boolean
  setHydrated: () => void
  isStreaming: boolean
  setIsStreaming: (isStreaming: boolean) => void
  messages: Mensagem[]
  setMessages: (
    messages: Mensagem[] | ((anteriores: Mensagem[]) => Mensagem[])
  ) => void
  chatInputRef: React.RefObject<HTMLTextAreaElement | null>
  selectedModel: string
  setSelectedModel: (model: string) => void
  conversas: Conversa[] | null
  setConversas: (
    conversas:
      | Conversa[]
      | null
      | ((anteriores: Conversa[] | null) => Conversa[] | null)
  ) => void

  // Pastas de projeto (só no navegador)
  folders: ProjectFolder[]
  setFolders: (folders: ProjectFolder[]) => void
  addFolder: (folder: ProjectFolder) => void
  deleteFolder: (folderId: string) => void
  sessionFolders: Record<string, string> // conversa_id -> folder_id
  setSessionFolder: (sessionId: string, folderId: string | null) => void
  activeFolderId: string | null
  setActiveFolderId: (folderId: string | null) => void

  searchQuery: string
  setSearchQuery: (query: string) => void
}

export const useStore = create<Store>()(
  persist(
    (set) => ({
      hydrated: false,
      setHydrated: () => set({ hydrated: true }),
      isStreaming: false,
      setIsStreaming: (isStreaming) => set({ isStreaming }),
      messages: [],
      setMessages: (messages) =>
        set((state) => ({
          messages:
            typeof messages === 'function' ? messages(state.messages) : messages
        })),
      chatInputRef: { current: null },
      selectedModel: '',
      setSelectedModel: (selectedModel) => set({ selectedModel }),
      conversas: null,
      setConversas: (conversas) =>
        set((state) => ({
          conversas:
            typeof conversas === 'function'
              ? conversas(state.conversas)
              : conversas
        })),

      folders: [],
      setFolders: (folders) => set({ folders }),
      addFolder: (folder) =>
        set((state) => ({ folders: [...state.folders, folder] })),
      deleteFolder: (folderId) =>
        set((state) => ({
          folders: state.folders.filter((f) => f.id !== folderId),
          sessionFolders: Object.fromEntries(
            Object.entries(state.sessionFolders).filter(
              ([, f]) => f !== folderId
            )
          ),
          activeFolderId:
            state.activeFolderId === folderId ? null : state.activeFolderId
        })),
      sessionFolders: {},
      setSessionFolder: (sessionId, folderId) =>
        set((state) => {
          const sessionFolders = { ...state.sessionFolders }
          if (folderId === null) delete sessionFolders[sessionId]
          else sessionFolders[sessionId] = folderId
          return { sessionFolders }
        }),
      activeFolderId: null,
      setActiveFolderId: (activeFolderId) => set({ activeFolderId }),

      searchQuery: '',
      setSearchQuery: (searchQuery) => set({ searchQuery })
    }),
    {
      name: 'endpoint-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        folders: state.folders,
        sessionFolders: state.sessionFolders,
        selectedModel: state.selectedModel
      }),
      onRehydrateStorage: () => (state) => {
        state?.setHydrated?.()
      }
    }
  )
)
