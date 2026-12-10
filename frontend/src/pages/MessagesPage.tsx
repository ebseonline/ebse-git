import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { Avatar } from '../components/Avatar'
import { PageLoader } from '../components/PageLoader'
import { QuotationCard } from '../components/QuotationCard'
import { EmptyState, ErrorState } from '../components/States'
import { VerifiedBadge } from '../components/VerifiedBadge'
import { useAsync } from '../hooks/useAsync'
import { useUnread } from '../hooks/useUnread'
import { getListing } from '../services/catalog'
import { getPublicCreator } from '../services/creators'
import { parseApiError } from '../services/errors'
import {
  acceptQuotation,
  declineQuotation,
  getConversation,
  getConversations,
  getMessages,
  markConversationRead,
  sendMessage,
  startConversation,
} from '../services/marketplace'
import type { Conversation, Message } from '../types/marketplace'
import { formatMessageTime } from '../utils/marketplace'

const THREAD_POLL_MS = 5_000
const INBOX_POLL_MS = 15_000

// Inbox ------------------------------------------------------------------------------------------

function Inbox({ activeId }: { activeId?: string }) {
  const { data, error, reload } = useAsync('conversations', getConversations)

  useEffect(() => {
    const timer = window.setInterval(() => document.visibilityState === 'visible' && reload(), INBOX_POLL_MS)
    return () => window.clearInterval(timer)
  }, [reload])

  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <p className="muted inbox-loading">Loading conversations…</p>
  if (data.length === 0) {
    return (
      <EmptyState title="No messages yet">
        <p>Message a creator from any listing or profile. Quotations and requests also appear here.</p>
      </EmptyState>
    )
  }
  return (
    <ul className="inbox" aria-label="Conversations">
      {data.map((conversation) => (
        <li key={conversation.id}>
          <Link
            to={`/messages/${conversation.id}`}
            className={`inbox-item${conversation.id === activeId ? ' is-active' : ''}${conversation.unread_count ? ' is-unread' : ''}`}
            aria-current={conversation.id === activeId ? 'page' : undefined}
          >
            <Avatar name={conversation.other.name} photo={conversation.other.photo} size="small" />
            <span className="inbox-text">
              <span className="inbox-name">
                {conversation.other.name}
                <span className="inbox-role">{conversation.my_role === 'creator' ? 'Customer' : 'Creator'}</span>
              </span>
              <span className="inbox-preview">
                {conversation.last_message ? `${conversation.last_message.is_mine ? 'You: ' : ''}${conversation.last_message.body}` : ''}
              </span>
            </span>
            <span className="inbox-meta">
              {conversation.last_message_at && <small>{formatMessageTime(conversation.last_message_at)}</small>}
              {conversation.unread_count > 0 && (
                <span className="badge" aria-label={`${conversation.unread_count} unread`}>
                  {conversation.unread_count}
                </span>
              )}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

// One message ------------------------------------------------------------------------------------

function MessageItem({ message, role, onChanged }: { message: Message; role: Conversation['my_role']; onChanged: () => void }) {
  const requestLink = message.requirement
    ? role === 'customer'
      ? `/needs/${message.requirement.id}`
      : `/creator/requests/${message.requirement.id}`
    : null

  if (message.kind === 'QUOTATION' && message.quotation) {
    return (
      <li className="message-event">
        <p className="message-event-title">
          {message.is_mine ? 'You sent a quotation' : 'Quotation received'}
          {requestLink && (
            <>
              {' for '}
              <Link to={requestLink}>{message.requirement!.title}</Link>
            </>
          )}
        </p>
        <QuotationCard
          quotation={message.quotation}
          showCreator={false}
          compact
          onAccept={role === 'customer' ? async (q) => { await acceptQuotation(q.id); onChanged() } : undefined}
          onDecline={role === 'customer' ? async (q) => { await declineQuotation(q.id); onChanged() } : undefined}
          canOrder={role === 'customer'}
        />
        <small className="muted">{formatMessageTime(message.created_at)}</small>
      </li>
    )
  }

  if (message.kind !== 'TEXT') {
    return (
      <li className="message-system">
        <span>
          {message.body}
          {requestLink && (
            <>
              {' · '}
              <Link to={requestLink}>View request</Link>
            </>
          )}
          {message.order && (
            <>
              {' · '}
              <Link to={role === 'customer' ? `/orders/${message.order.id}` : `/creator/orders/${message.order.id}`}>
                View order
              </Link>
            </>
          )}
        </span>
        <small>{formatMessageTime(message.created_at)}</small>
      </li>
    )
  }

  return (
    <li className={`message${message.is_mine ? ' is-mine' : ''}`}>
      {message.listing && (
        <Link to={`/l/${message.listing.slug}`} className="message-context">
          About: {message.listing.title}
        </Link>
      )}
      <p className="message-body">{message.body}</p>
      <small className="message-time">{formatMessageTime(message.created_at)}</small>
      {message.is_mine && message.hidden_contact_info && (
        <small className="message-note">Contact details were hidden. Keep the conversation on EBSE.</small>
      )}
    </li>
  )
}

// Composer ---------------------------------------------------------------------------------------

function Composer({ onSend, placeholder }: { onSend: (body: string) => Promise<void>; placeholder: string }) {
  const [body, setBody] = useState('')
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const submit = async (event?: FormEvent) => {
    event?.preventDefault()
    const text = body.trim()
    if (!text || sending) return
    setSending(true)
    setProblem(null)
    try {
      await onSend(text)
      setBody('')
    } catch (error) {
      const parsed = parseApiError(error)
      setProblem(parsed.fieldErrors.body ?? parsed.message)
    } finally {
      setSending(false)
    }
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      {problem && (
        <p className="field-error" role="alert">
          {problem}
        </p>
      )}
      <div className="composer-row">
        <textarea
          aria-label="Message"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          maxLength={2000}
          rows={2}
        />
        <button type="submit" className="button" disabled={sending || !body.trim()}>
          {sending ? 'Sending…' : 'Send'}
        </button>
      </div>
      <small className="muted">Enter to send, Shift+Enter for a new line. Phone numbers and emails are hidden.</small>
    </form>
  )
}

// Thread -----------------------------------------------------------------------------------------

function Thread({ id }: { id: string }) {
  const { refresh: refreshUnread } = useUnread()
  const conversation = useAsync(`conversation:${id}`, () => getConversation(id))
  const [messages, setMessages] = useState<Message[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  const latest = useRef<string | undefined>(undefined)
  const bottom = useRef<HTMLDivElement>(null)

  const markRead = useCallback(() => {
    markConversationRead(id).then(refreshUnread).catch(() => {})
  }, [id, refreshUnread])

  // Full load (on open, and after accepting/declining a quotation).
  useEffect(() => {
    let active = true
    getMessages(id)
      .then((items) => {
        if (!active) return
        latest.current = items.at(-1)?.created_at
        setMessages(items)
        setLoadError(null)
        markRead()
      })
      .catch((error) => active && setLoadError(parseApiError(error).message))
    return () => {
      active = false
    }
  }, [id, version, markRead])

  // Poll for new messages while the thread is open and visible.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState !== 'visible' || latest.current === undefined) return
      getMessages(id, latest.current)
        .then((items) => {
          if (items.length === 0) return
          latest.current = items.at(-1)!.created_at
          setMessages((current) => {
            const known = new Set((current ?? []).map((m) => m.id))
            return [...(current ?? []), ...items.filter((m) => !known.has(m.id))]
          })
          if (items.some((m) => !m.is_mine)) markRead()
        })
        .catch(() => {})
    }, THREAD_POLL_MS)
    return () => window.clearInterval(timer)
  }, [id, markRead])

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [messages?.length])

  if (conversation.error?.status === 404) return <EmptyState title="Conversation not found" />
  if (conversation.error || loadError) {
    return <ErrorState message={conversation.error?.message ?? loadError!} onRetry={() => setVersion((v) => v + 1)} />
  }
  if (!conversation.data || !messages) return <PageLoader />

  const { other, my_role } = conversation.data
  const send = async (body: string) => {
    const message = await sendMessage(id, body)
    latest.current = message.created_at
    setMessages((current) => [...(current ?? []), message])
  }

  return (
    <div className="thread">
      <header className="thread-head">
        <Link to="/messages" className="thread-back" aria-label="Back to conversations">
          ←
        </Link>
        <Avatar name={other.name} photo={other.photo} size="small" />
        <div>
          <strong>{other.name}</strong> {other.is_verified_creator && <VerifiedBadge compact />}
          <p className="muted">
            {my_role === 'customer' && other.creator_slug ? <Link to={`/c/${other.creator_slug}`}>View profile</Link> : 'Customer'}
          </p>
        </div>
      </header>
      <ol className="messages" aria-live="polite">
        {messages.map((message) => (
          <MessageItem key={message.id} message={message} role={my_role} onChanged={() => setVersion((v) => v + 1)} />
        ))}
      </ol>
      <div ref={bottom} />
      <Composer onSend={send} placeholder={`Message ${other.name}`} />
    </div>
  )
}

// New conversation (from a listing or a creator profile) ----------------------------------------

function NewConversation() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const creatorSlug = params.get('creator') ?? ''
  const listingSlug = params.get('listing')
  const creator = useAsync(`new-conversation:${creatorSlug}`, () => getPublicCreator(creatorSlug))
  const listing = useAsync(`new-conversation-listing:${listingSlug}`, () =>
    listingSlug ? getListing(listingSlug) : Promise.resolve(undefined),
  )

  if (creator.error) return <ErrorState message="This creator isn't available." />
  if (!creator.data) return <PageLoader />

  const send = async (body: string) => {
    const conversation = await startConversation({ creator: creatorSlug, listing: listingSlug ?? undefined, body })
    navigate(`/messages/${conversation.id}`, { replace: true })
  }
  return (
    <div className="thread">
      <header className="thread-head">
        <Link to="/messages" className="thread-back" aria-label="Back to conversations">
          ←
        </Link>
        <Avatar name={creator.data.display_name} photo={creator.data.photo_thumbnail} size="small" />
        <div>
          <strong>{creator.data.display_name}</strong> {creator.data.is_verified && <VerifiedBadge compact />}
          {listing.data && <p className="muted">About: {listing.data.title}</p>}
        </div>
      </header>
      <div className="messages messages-empty">
        <p className="muted">Ask about availability, details or customisation. For a price, you can also request a quotation.</p>
      </div>
      <Composer onSend={send} placeholder={`Message ${creator.data.display_name}`} />
    </div>
  )
}

// Page -------------------------------------------------------------------------------------------

export function MessagesPage({ newConversation = false }: { newConversation?: boolean }) {
  const { id } = useParams()
  const isNew = newConversation
  const showThread = isNew || Boolean(id)

  return (
    <section className="page messages-page">
      <h1 className={showThread ? 'messages-title-thread' : undefined}>Messages</h1>
      <Alert tone="info">Keep conversations and payments on EBSE. Phone numbers and email addresses are hidden from the other person.</Alert>
      <div className={`messages-layout${showThread ? ' has-thread' : ''}`}>
        <aside className="messages-inbox">
          <Inbox activeId={isNew ? undefined : id} />
        </aside>
        <div className="messages-thread">
          {isNew ? <NewConversation /> : id ? <Thread key={id} id={id} /> : <p className="muted thread-placeholder">Choose a conversation.</p>}
        </div>
      </div>
    </section>
  )
}
