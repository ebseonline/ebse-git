import type {
  Conversation,
  CreatorRequest,
  CustomerRequest,
  Message,
  Quotation,
  QuotationInput,
  RequestInput,
} from '../types/marketplace'
import api from './api'

// "I Need…" requests (customer) ---------------------------------------------------------------

export async function getMyRequests(): Promise<CustomerRequest[]> {
  const { data } = await api.get<CustomerRequest[]>('/requirements/')
  return data
}

export async function createRequest(input: RequestInput): Promise<CustomerRequest> {
  const { data } = await api.post<CustomerRequest>('/requirements/', input)
  return data
}

export async function getMyRequest(id: string): Promise<CustomerRequest> {
  const { data } = await api.get<CustomerRequest>(`/requirements/${id}/`)
  return data
}

export async function closeRequest(id: string): Promise<CustomerRequest> {
  const { data } = await api.post<CustomerRequest>(`/requirements/${id}/close/`)
  return data
}

export async function acceptQuotation(id: string): Promise<Quotation> {
  const { data } = await api.post<Quotation>(`/quotations/${id}/accept/`)
  return data
}

export async function declineQuotation(id: string): Promise<Quotation> {
  const { data } = await api.post<Quotation>(`/quotations/${id}/decline/`)
  return data
}

// Requests and quotations (creator) -----------------------------------------------------------

export async function getRequestsForMe(): Promise<CreatorRequest[]> {
  const { data } = await api.get<CreatorRequest[]>('/requirements/for-me/')
  return data
}

export async function getRequestAsCreator(id: string): Promise<CreatorRequest> {
  const { data } = await api.get<CreatorRequest>(`/requirements/${id}/`)
  return data
}

export async function sendQuotation(requestId: string, input: QuotationInput): Promise<Quotation> {
  const { data } = await api.post<Quotation>(`/requirements/${requestId}/quotations/`, input)
  return data
}

export async function withdrawQuotation(id: string): Promise<Quotation> {
  const { data } = await api.post<Quotation>(`/quotations/${id}/withdraw/`)
  return data
}

export async function getSentQuotations(): Promise<Quotation[]> {
  const { data } = await api.get<Quotation[]>('/quotations/sent/')
  return data
}

// Messages ------------------------------------------------------------------------------------

export async function getConversations(): Promise<Conversation[]> {
  const { data } = await api.get<Conversation[]>('/conversations/')
  return data
}

export async function getConversation(id: string): Promise<Conversation> {
  const { data } = await api.get<Conversation>(`/conversations/${id}/`)
  return data
}

/** Customer → creator (optionally about a listing), or creator → customer of a request. */
export async function startConversation(input: {
  creator?: string
  listing?: string
  requirement?: string
  body: string
}): Promise<Conversation> {
  const { data } = await api.post<Conversation>('/conversations/', input)
  return data
}

/** All recent messages, or only those after `after` (ISO time) when polling. */
export async function getMessages(conversationId: string, after?: string): Promise<Message[]> {
  const { data } = await api.get<Message[]>(`/conversations/${conversationId}/messages/`, {
    params: after ? { after } : undefined,
  })
  return data
}

export async function sendMessage(conversationId: string, body: string): Promise<Message> {
  const { data } = await api.post<Message>(`/conversations/${conversationId}/messages/`, { body })
  return data
}

export async function markConversationRead(conversationId: string): Promise<void> {
  await api.post(`/conversations/${conversationId}/read/`)
}

export async function getUnreadCount(): Promise<number> {
  const { data } = await api.get<{ unread_messages: number }>('/conversations/unread/')
  return data.unread_messages
}
