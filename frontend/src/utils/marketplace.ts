import type { OrderLineKind, OrderStatus } from '../types/orders'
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

export const ORDER_STATUS: Record<OrderStatus, { tone: string; customer: string; creator: string }> = {
  AWAITING_PAYMENT: { tone: 'tag-warning', customer: 'Waiting for your payment', creator: 'Awaiting payment' },
  PAID: { tone: 'tag-brand', customer: 'Paid · waiting for the creator to start', creator: 'Paid · ready to start' },
  IN_PROGRESS: { tone: 'tag-brand', customer: 'In progress', creator: 'In progress' },
  DELIVERED: { tone: 'tag-success', customer: 'Delivered / ready · please confirm', creator: 'Delivered · waiting for the customer' },
  COMPLETED: { tone: 'tag-success', customer: 'Completed', creator: 'Completed' },
  CANCELLED: { tone: 'tag-neutral', customer: 'Cancelled', creator: 'Cancelled' },
  PROBLEM_REPORTED: {
    tone: 'tag-warning',
    customer: 'Problem reported · EBSE is looking into it',
    creator: 'Problem reported · EBSE is looking into it',
  },
}

const ORDER_LINE_LABEL: Record<OrderLineKind, string> = {
  ITEM: 'Item',
  BASE: 'Base price',
  CUSTOMISATION: 'Customisation',
  TRAVEL: 'Travel',
  DELIVERY: 'Delivery',
  OTHER: 'Other',
}

/** "Crochet Teddy × 2", "Mehndi · 3 hours", or the quotation line label. */
export function orderLineText(line: { kind: OrderLineKind; description: string; quantity: number; unit_label: string }): string {
  if (line.kind !== 'ITEM') return line.description || ORDER_LINE_LABEL[line.kind]
  if (line.unit_label) return `${line.description} · ${line.quantity} ${line.unit_label}${line.quantity === 1 ? '' : 's'}`
  return line.quantity > 1 ? `${line.description} × ${line.quantity}` : line.description
}
