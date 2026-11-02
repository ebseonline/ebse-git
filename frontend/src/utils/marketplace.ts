import type { QuotationLineKind, QuotationStatus, RequestStatus } from '../types/marketplace'

export const REQUEST_STATUS: Record<RequestStatus, { label: string; tone: string }> = {
  OPEN: { label: 'Open', tone: 'tag-success' },
  ACCEPTED: { label: 'Quotation accepted', tone: 'tag-brand' },
  CLOSED: { label: 'Closed', tone: 'tag-neutral' },
  EXPIRED: { label: 'Expired', tone: 'tag-neutral' },
}

export const QUOTATION_STATUS: Record<QuotationStatus, { label: string; tone: string }> = {
  SENT: { label: 'Waiting for answer', tone: 'tag-warning' },
  ACCEPTED: { label: 'Accepted', tone: 'tag-success' },
  DECLINED: { label: 'Declined', tone: 'tag-neutral' },
  WITHDRAWN: { label: 'Withdrawn', tone: 'tag-neutral' },
  CLOSED: { label: 'Closed', tone: 'tag-neutral' },
  EXPIRED: { label: 'Expired', tone: 'tag-neutral' },
}

export const LINE_KINDS: { kind: QuotationLineKind; label: string; hint: string }[] = [
  { kind: 'BASE', label: 'Base price', hint: 'The product or service itself' },
  { kind: 'CUSTOMISATION', label: 'Customisation', hint: 'Changes the customer asked for' },
  { kind: 'TRAVEL', label: 'Travel', hint: 'If you go to the customer' },
  { kind: 'DELIVERY', label: 'Delivery', hint: 'Delivery or courier' },
  { kind: 'OTHER', label: 'Other', hint: 'Anything else' },
]

export const lineLabel = (kind: QuotationLineKind) => LINE_KINDS.find((k) => k.kind === kind)?.label ?? kind

const dateFormat = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
const timeFormat = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' })

export function formatDate(value: string | null): string {
  return value ? dateFormat.format(new Date(value)) : ''
}

/** "10:42 am" today, "3 Nov" otherwise. */
export function formatMessageTime(value: string): string {
  const date = new Date(value)
  const today = new Date()
  return date.toDateString() === today.toDateString() ? timeFormat.format(date) : dateFormat.format(date)
}

export function daysLeft(value: string): string {
  const ms = new Date(value).getTime() - Date.now()
  if (ms <= 0) return 'expired'
  const days = Math.ceil(ms / 86_400_000)
  return days === 1 ? 'less than a day left' : `${days} days left`
}
