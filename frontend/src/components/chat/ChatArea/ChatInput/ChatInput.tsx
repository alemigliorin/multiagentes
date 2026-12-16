'use client'

import { useState, useRef, useEffect } from 'react'
import { toast } from 'sonner'
import { TextArea } from '@/components/ui/textarea'
import { Button } from '@/components/ui/button'
import { useStore } from '@/store'
import useConversa from '@/hooks/useConversa'
import { api } from '@/api/v2'
import type { Midia } from '@/types/v2'
import {
  Plus,
  Wrench,
  Bot,
  Mic,
  ArrowUp,
  ChevronDown,
  X,
  Download,
  ImageIcon
} from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '@/components/ui/dropdown-menu'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '@/components/ui/dialog'

const ChatInput = () => {
  const { chatInputRef, folders, sessionFolders, setSessionFolder } = useStore()
  const { conversaId: sessionId, enviar } = useConversa()
  const [inputMessage, setInputMessage] = useState('')
  const isStreaming = useStore((state) => state.isStreaming)

  // PDF Temp Upload
  const [selectedTempFile, setSelectedTempFile] = useState<File | null>(null)
  const [isUploadingTemp, setIsUploadingTemp] = useState(false)

  // Video Upload
  const [isVideoModalOpen, setIsVideoModalOpen] = useState(false)
  const [videoCreatorName, setVideoCreatorName] = useState('')
  const [selectedVideoFile, setSelectedVideoFile] = useState<File | null>(null)
  const [isUploadingVideo, setIsUploadingVideo] = useState(false)

  // Media Gallery
  const [isMediaGalleryOpen, setIsMediaGalleryOpen] = useState(false)
  const [mediaFiles, setMediaFiles] = useState<Midia[]>([])
  const [isLoadingMedia, setIsLoadingMedia] = useState(false)

  const [isToolsMenuOpen, setIsToolsMenuOpen] = useState(false)

  const tempFileInputRef = useRef<HTMLInputElement>(null)
  const ragFileInputRef = useRef<HTMLInputElement>(null)
  const videoFileInputRef = useRef<HTMLInputElement>(null)

  // -- FIX DEFINITIVO PARA TRAVAMENTO DE UI (RADIX UI / POINTER-EVENTS) --
  // Garante agressivamente que o corpo e o html nunca fiquem "presos" sem eventos de clique
  useEffect(() => {
    if (!isMediaGalleryOpen && !isVideoModalOpen && !isToolsMenuOpen) {
      const timeoutId = setTimeout(() => {
        if (document.body.style.pointerEvents === 'none') {
          document.body.style.pointerEvents = 'auto'
          document.body.style.removeProperty('pointer-events')
        }
        if (document.documentElement.style.pointerEvents === 'none') {
          document.documentElement.style.pointerEvents = 'auto'
          document.documentElement.style.removeProperty('pointer-events')
        }
      }, 150)
      return () => clearTimeout(timeoutId)
    }
  }, [isMediaGalleryOpen, isVideoModalOpen, isToolsMenuOpen])

  // -- CARREGAMENTO DE MÍDIA SEPARADO DO MENU --
  // Evita que o menu trave enquanto espera a resposta do backend
  useEffect(() => {
    if (isMediaGalleryOpen) {
      const loadMedia = async () => {
        setIsLoadingMedia(true)
        try {
          setMediaFiles(await api.midias())
        } catch {
          toast.error('Erro ao carregar mídias')
        } finally {
          setIsLoadingMedia(false)
        }
      }
      loadMedia()
    }
  }, [isMediaGalleryOpen])

  const handleSubmit = async () => {
    if (!inputMessage.trim() && !selectedTempFile) return
    setIsUploadingTemp(true)

    let messageToSend = inputMessage

    if (selectedTempFile) {
      const toastId = toast.loading(`Analisando ${selectedTempFile.name}...`)
      try {
        const pdf = await api.extrairPdf(selectedTempFile)
        const aviso = pdf.truncado
          ? '\n[Texto cortado: o documento é maior que o limite de uma mensagem.]'
          : ''
        messageToSend = `[DOCUMENTO ANEXADO: ${pdf.nome}]\n${pdf.texto}${aviso}\n[FIM DO DOCUMENTO]\n\n${messageToSend}`
        setSelectedTempFile(null)
        toast.dismiss(toastId)
      } catch (err) {
        toast.error(
          `Não foi possível ler o PDF: ${err instanceof Error ? err.message : String(err)}`,
          { id: toastId }
        )
        setIsUploadingTemp(false)
        return
      }
    }

    setInputMessage('')
    setIsUploadingTemp(false)
    try {
      if (messageToSend.trim() !== '') {
        await enviar(messageToSend)
      }
    } catch (error) {
      toast.error(
        `Erro: ${error instanceof Error ? error.message : String(error)}`
      )
    }
  }

  const handleRagUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const toastId = toast.loading(
      `Indexando ${file.name} na sua base de documentos...`
    )
    try {
      const doc = await api.indexarPdf(file)
      toast.success(
        `${doc.nome} indexado: ${doc.paginas} páginas, ${doc.trechos} trechos. O Agente de PDF já pode consultá-lo.`,
        {
          id: toastId
        }
      )
    } catch (err) {
      toast.error(
        `Não foi possível indexar: ${err instanceof Error ? err.message : String(err)}`,
        { id: toastId }
      )
    }
    if (ragFileInputRef.current) ragFileInputRef.current.value = ''
  }

  const handleVideoSubmit = async () => {
    if (!videoCreatorName.trim() || !selectedVideoFile) {
      toast.error('Preencha o nome do criador e selecione um vídeo.')
      return
    }
    setIsUploadingVideo(true)
    const toastId = toast.loading(`Transcrevendo ${selectedVideoFile.name}...`)
    try {
      const resultado = await api.transcrever(
        videoCreatorName,
        selectedVideoFile
      )
      toast.success(
        `Roteiro de ${resultado.criador} salvo (${resultado.caracteres} caracteres). O vídeo foi descartado.`,
        {
          id: toastId
        }
      )
      setIsVideoModalOpen(false)
      setVideoCreatorName('')
      setSelectedVideoFile(null)
    } catch (err) {
      toast.error(
        `Não foi possível transcrever: ${err instanceof Error ? err.message : String(err)}`,
        { id: toastId }
      )
    }
    setIsUploadingVideo(false)
    if (videoFileInputRef.current) videoFileInputRef.current.value = ''
  }

  const currentFolderId = sessionId ? sessionFolders[sessionId] || '' : ''

  return (
    <div className="mx-auto w-full max-w-2xl pb-4">
      {/* Input Card */}
      <div className="rounded-2xl border border-input-border bg-card shadow-input">
        {/* Attachment Pill */}
        {selectedTempFile && (
          <div className="px-4 pb-1 pt-4">
            <div className="border-brand/30 flex w-max items-center gap-2 rounded-md border bg-transparent px-3 py-1.5 text-xs text-foreground shadow-sm">
              <span className="max-w-[200px] truncate">
                {selectedTempFile.name}
              </span>
              <button
                disabled={isUploadingTemp}
                onClick={() => setSelectedTempFile(null)}
                className="transition-colors hover:text-red-500"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}

        {/* Text input area */}
        <div className="px-4 pt-3">
          <TextArea
            placeholder="O que posso fazer por você?"
            value={inputMessage}
            onChange={(e) => setInputMessage(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === 'Enter' &&
                !e.nativeEvent.isComposing &&
                !e.shiftKey &&
                !isStreaming &&
                !isUploadingTemp
              ) {
                e.preventDefault()
                handleSubmit()
              }
            }}
            className="w-full resize-none border-0 bg-transparent p-0 text-sm text-foreground placeholder:text-muted focus:outline-none focus:ring-0"
            disabled={isUploadingTemp || isStreaming}
            ref={chatInputRef}
          />
        </div>

        {/* Toolbar */}
        <div className="flex items-center justify-between px-3 pb-2.5 pt-1">
          <div className="flex items-center gap-1">
            {/* Hidden Input for PDF */}
            <input
              type="file"
              accept=".pdf"
              className="hidden"
              ref={tempFileInputRef}
              onChange={(e) => setSelectedTempFile(e.target.files?.[0] || null)}
            />

            {/* Ferramentas button */}
            <input
              type="file"
              accept=".pdf"
              className="hidden"
              ref={ragFileInputRef}
              onChange={handleRagUpload}
            />
            <DropdownMenu
              open={isToolsMenuOpen}
              onOpenChange={setIsToolsMenuOpen}
            >
              <DropdownMenuTrigger asChild>
                <button className="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-sm text-muted outline-none ring-0 transition-colors hover:bg-sidebar-hover hover:text-foreground">
                  <Wrench className="h-3.5 w-3.5" />
                  <span className="text-xs font-medium">Ferramentas</span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="start"
                className="z-50 w-64 rounded-xl border-border bg-background p-1 shadow-md"
              >
                <DropdownMenuItem
                  className="cursor-pointer rounded-lg px-3 py-2 text-sm text-foreground hover:bg-sidebar-hover focus:bg-sidebar-hover"
                  onSelect={(e) => {
                    e.preventDefault()
                    tempFileInputRef.current?.click()
                  }}
                >
                  <Plus className="mr-2 h-3.5 w-3.5" />
                  Anexar PDF a esta mensagem
                </DropdownMenuItem>
                <DropdownMenuItem
                  className="cursor-pointer rounded-lg px-3 py-2 text-sm text-foreground hover:bg-sidebar-hover focus:bg-sidebar-hover"
                  onSelect={(e) => {
                    e.preventDefault()
                    ragFileInputRef.current?.click()
                  }}
                >
                  <Bot className="mr-2 h-3.5 w-3.5" />
                  Indexar PDF na base de documentos
                </DropdownMenuItem>
                <DropdownMenuItem
                  className="cursor-pointer rounded-lg px-3 py-2 text-sm text-foreground hover:bg-sidebar-hover focus:bg-sidebar-hover"
                  onSelect={(e) => {
                    e.preventDefault()
                    setIsToolsMenuOpen(false)
                    setTimeout(() => setIsVideoModalOpen(true), 150)
                  }}
                >
                  <Mic className="mr-2 h-3.5 w-3.5" />
                  Transcrever vídeo de criador
                </DropdownMenuItem>
                <DropdownMenuItem
                  className="cursor-pointer rounded-lg px-3 py-2 text-sm text-foreground hover:bg-sidebar-hover focus:bg-sidebar-hover"
                  onSelect={(e) => {
                    e.preventDefault()
                    setIsToolsMenuOpen(false)
                    setTimeout(() => setIsMediaGalleryOpen(true), 150)
                  }}
                >
                  <Download className="mr-2 h-3.5 w-3.5" />
                  Minhas imagens e vídeos
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>

            {/* Experts button */}
            <button className="flex hidden h-8 items-center gap-1.5 rounded-lg px-2.5 text-sm text-muted transition-colors hover:bg-sidebar-hover hover:text-foreground">
              <Bot className="h-3.5 w-3.5" />
              <span className="text-xs font-medium">Experts</span>
              <ChevronDown className="h-3 w-3" />
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            {/* Folder Selector */}
            {sessionId && folders.length > 0 && (
              <select
                value={currentFolderId}
                onChange={(e) => {
                  const val = e.target.value
                  setSessionFolder(sessionId, val === '' ? null : val)
                  toast.success(
                    val === ''
                      ? 'Chat removido da pasta'
                      : 'Chat movido para a pasta'
                  )
                }}
                className="h-8 max-w-[120px] rounded-lg border border-border bg-sidebar-bg px-2 text-xs text-muted-foreground outline-none focus:ring-1 focus:ring-brand"
                title="Mover para Projeto"
              >
                <option value="">Sem Projeto</option>
                {folders.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            )}

            {/* Send button */}
            <Button
              onClick={handleSubmit}
              disabled={
                (!inputMessage.trim() || isStreaming || isUploadingTemp) &&
                !selectedTempFile
              }
              size="icon"
              className="hover:bg-brand/90 h-8 w-8 rounded-lg bg-brand text-white transition-all disabled:opacity-30"
            >
              <ArrowUp className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>

      {/* Video Upload Modal */}
      <Dialog open={isVideoModalOpen} onOpenChange={setIsVideoModalOpen}>
        <DialogContent className="z-50 rounded-xl border-border bg-card shadow-xl sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="text-lg text-foreground">
              Transcrever vídeo de criador
            </DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              O vídeo é transcrito e só o texto fica na base de roteiros do
              Copywriter. Até 25 MB; o arquivo não é guardado.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-5 py-4">
            <div className="flex flex-col gap-2">
              <label className="text-xs font-semibold uppercase tracking-widest text-foreground">
                Nome do Criador
              </label>
              <input
                type="text"
                placeholder="Ex: jeffnippard"
                value={videoCreatorName}
                onChange={(e) => setVideoCreatorName(e.target.value)}
                className="w-full rounded-lg border border-input-border bg-input-bg px-3 py-2 text-sm text-foreground outline-none focus:ring-1 focus:ring-brand"
              />
            </div>
            <div className="flex flex-col gap-2">
              <label className="text-xs font-semibold uppercase tracking-widest text-foreground">
                Arquivo do Vídeo
              </label>
              <input
                type="file"
                accept=".mp4,.mp3,.m4a,.wav,.webm,.ogg,.mpeg,.mpga"
                ref={videoFileInputRef}
                onChange={(e) =>
                  setSelectedVideoFile(e.target.files?.[0] || null)
                }
                className="hover:file:bg-brand/90 w-full rounded-lg border border-input-border bg-input-bg p-2 text-sm text-foreground transition-colors file:mr-4 file:cursor-pointer file:rounded-md file:border-0 file:bg-brand file:px-4 file:py-2 file:text-xs file:font-semibold file:text-white"
              />
            </div>
          </div>
          <DialogFooter className="mt-2 gap-2 sm:justify-end">
            <Button
              variant="ghost"
              onClick={() => setIsVideoModalOpen(false)}
              className="h-9 text-sm text-muted-foreground hover:text-foreground"
            >
              Cancelar
            </Button>
            <Button
              disabled={
                isUploadingVideo || !videoCreatorName || !selectedVideoFile
              }
              onClick={handleVideoSubmit}
              className="hover:bg-brand/90 h-9 bg-brand text-sm text-white"
            >
              {isUploadingVideo ? 'Transcrevendo...' : 'Transcrever'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Media Gallery Modal */}
      <Dialog open={isMediaGalleryOpen} onOpenChange={setIsMediaGalleryOpen}>
        <DialogContent className="z-50 max-h-[80vh] overflow-y-auto rounded-xl border-border bg-card shadow-xl sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-lg text-foreground">
              <ImageIcon className="h-5 w-5" />
              Minhas imagens e vídeos
            </DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              Gerados pelo Criador de Mídia. Os links valem por 7 dias e são
              renovados a cada abertura.
            </DialogDescription>
          </DialogHeader>
          <div className="py-4">
            {isLoadingMedia ? (
              <div className="flex items-center justify-center py-8">
                <p className="text-sm text-muted-foreground">Carregando...</p>
              </div>
            ) : mediaFiles.length === 0 ? (
              <div className="flex flex-col items-center justify-center gap-2 py-8">
                <ImageIcon className="h-10 w-10 text-muted" />
                <p className="text-sm text-muted-foreground">
                  Nenhuma mídia gerada ainda.
                </p>
                <p className="text-xs text-muted">
                  Peça ao agente para gerar uma imagem ou vídeo.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-4">
                {mediaFiles.map((file) => {
                  const fullUrl = file.url || undefined
                  const date = new Date(file.criada_em).toLocaleString('pt-BR')
                  const situacao =
                    file.estado === 'pronta'
                      ? date
                      : file.estado === 'processando'
                        ? 'Em produção'
                        : `Falhou: ${file.erro || ''}`

                  return (
                    <div
                      key={file.midia_id}
                      className="bg-background-secondary/30 group relative flex flex-col gap-2 rounded-lg border border-border p-2"
                    >
                      {file.tipo === 'imagem' && fullUrl ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={fullUrl}
                          alt={file.prompt}
                          className="h-36 w-full rounded-md object-cover"
                          onError={(e) => {
                            e.currentTarget.style.display = 'none'
                          }}
                        />
                      ) : file.tipo === 'video' && fullUrl ? (
                        <video
                          src={fullUrl}
                          controls
                          className="h-36 w-full rounded-md bg-black object-contain"
                        />
                      ) : (
                        <div className="flex h-36 items-center justify-center rounded-md bg-background-secondary">
                          <p className="text-xs text-muted">
                            {file.tipo === 'video' ? 'Vídeo' : 'Imagem'}
                          </p>
                        </div>
                      )}
                      <div className="flex items-center justify-between gap-1">
                        <div className="min-w-0 flex-1">
                          <p
                            className="truncate text-xs font-medium text-foreground"
                            title={file.prompt}
                          >
                            {file.prompt}
                          </p>
                          <p className="text-[10px] text-muted">{situacao}</p>
                        </div>
                        {fullUrl && (
                          <a
                            href={fullUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            download
                            className="hover:bg-accent/80 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-accent text-primary transition-colors"
                            title="Baixar"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default ChatInput
