import type { Mensagem } from '@/types/v2'

import { AgentMessage, UserMessage } from './MessageItem'
import ChatBlankState from './ChatBlankState'

const Messages = ({ messages }: { messages: Mensagem[] }) => {
  if (messages.length === 0) return <ChatBlankState />
  return (
    <>
      {messages.map((message, index) =>
        message.papel === 'assistente' ? (
          <AgentMessage key={index} message={message} />
        ) : (
          <UserMessage key={index} message={message} />
        )
      )}
    </>
  )
}

export default Messages
