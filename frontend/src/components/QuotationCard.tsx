import { useState } from 'react'
import { Link } from 'react-router-dom'

import { parseApiError } from '../services/errors'
import type { Quotation } from '../types/marketplace'
import { formatPrice } from '../utils/format'
import { daysLeft, formatDate, lineLabel, QUOTATION_STATUS } from '../utils/marketplace'
import { Avatar } from './Avatar'
import { VerifiedBadge } from './VerifiedBadge'

interface Props {
  quotation: Quotation
  /** Customer actions; shown only while the quotation is waiting. */
  onAccept?: (quotation: Quotation) => Promise<unknown>
  onDecline?: (quotation: Quotation) => Promise<unknown>
  /** Creator action. */
  onWithdraw?: (quotation: Quotation) => Promise<unknown>
  /** Customer view: an accepted quotation can be ordered and paid. */
  canOrder?: boolean
  showCreator?: boolean
  compact?: boolean
}

export function QuotationCard({
  quotation,
  onAccept,
  onDecline,
  onWithdraw,
  canOrder = false,
  showCreator = true,
  compact = false,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const status = QUOTATION_STATUS[quotation.status]
  const waiting = quotation.status === 'SENT'

  const act = async (action: (q: Quotation) => Promise<unknown>, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return
    setBusy(true)
    setProblem(null)
    try {
      await action(quotation)
    } catch (error) {
      setProblem(parseApiError(error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className={`quotation-card${compact ? ' quotation-card-compact' : ''}`} aria-label="Quotation">
      <header className="quotation-head">
        {showCreator && (
          <span className="quotation-creator">
            <Avatar name={quotation.creator.display_name} photo={quotation.creator.photo} size="small" />
            <Link to={`/c/${quotation.creator.slug}`}>{quotation.creator.display_name}</Link>
            {quotation.creator.is_verified && <VerifiedBadge compact />}
          </span>
        )}
        <span className={`tag ${status.tone}`}>{status.label}</span>
      </header>

      <table className="quotation-lines">
        <tbody>
          {quotation.lines.map((line, index) => (
            <tr key={index}>
              <th scope="row">
                {lineLabel(line.kind)}
                {line.description && <small>{line.description}</small>}
              </th>
              <td>{formatPrice(line.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Total</th>
            <td>{formatPrice(quotation.total)}</td>
          </tr>
        </tfoot>
      </table>

      {quotation.message && <p className="quotation-message">“{quotation.message}”</p>}
      <p className="muted quotation-validity">
        {waiting
          ? `Valid until ${formatDate(quotation.valid_until)} (${daysLeft(quotation.valid_until)})`
          : `Sent ${formatDate(quotation.created_at)}`}
      </p>

      {waiting && (onAccept || onDecline || onWithdraw) && (
        <div className="quotation-actions">
          {onAccept && (
            <button
              type="button"
              className="button"
              disabled={busy}
              onClick={() =>
                act(onAccept, `Accept this quotation of ${formatPrice(quotation.total)}? Other quotations for this request will be closed.`)
              }
            >
              Accept quotation
            </button>
          )}
          {onDecline && (
            <button type="button" className="button button-secondary" disabled={busy} onClick={() => act(onDecline, 'Decline this quotation?')}>
              Decline
            </button>
          )}
          {onWithdraw && (
            <button type="button" className="button button-secondary" disabled={busy} onClick={() => act(onWithdraw, 'Withdraw your quotation? You can’t send another one for this request.')}>
              Withdraw
            </button>
          )}
        </div>
      )}
      {quotation.status === 'ACCEPTED' &&
        (canOrder ? (
          <div className="quotation-next">
            <p>Accepted. Place the order and pay on EBSE to confirm it.</p>
            <Link to={`/checkout?quotation=${quotation.id}`} className="button">
              Order and pay
            </Link>
          </div>
        ) : (
          <p className="quotation-next">Accepted. The customer can now order and pay on EBSE.</p>
        ))}
      {problem && (
        <p className="field-error" role="alert">
          {problem}
        </p>
      )}
    </article>
  )
}
