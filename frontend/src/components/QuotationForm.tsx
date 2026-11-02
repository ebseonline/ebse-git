import { useState, type FormEvent } from 'react'

import { useSubmit } from '../hooks/useSubmit'
import type { Quotation, QuotationInput, QuotationLineKind } from '../types/marketplace'
import { formatPrice } from '../utils/format'
import { LINE_KINDS } from '../utils/marketplace'
import { Alert } from './Alert'
import { TextAreaField } from './FormField'

interface Line {
  kind: QuotationLineKind
  description: string
  amount: string
}

const STARTER: Line[] = [
  { kind: 'BASE', description: '', amount: '' },
  { kind: 'CUSTOMISATION', description: '', amount: '' },
  { kind: 'TRAVEL', description: '', amount: '' },
  { kind: 'DELIVERY', description: '', amount: '' },
]

const VALIDITY = [3, 7, 14, 30]

interface Props {
  onSend: (input: QuotationInput) => Promise<Quotation>
}

/** Structured quotation: standard lines (empty ones are left out), a note, and validity. */
export function QuotationForm({ onSend }: Props) {
  const [lines, setLines] = useState<Line[]>(STARTER)
  const [message, setMessage] = useState('')
  const [validDays, setValidDays] = useState(7)
  const { submitting, error, run } = useSubmit()

  const filled = lines.filter((line) => line.amount.trim() !== '')
  const total = filled.reduce((sum, line) => sum + (Number(line.amount) || 0), 0)

  const update = (index: number, changes: Partial<Line>) =>
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...changes } : line)))

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    await run(() =>
      onSend({
        lines: filled.map((line) => ({ ...line, amount: line.amount.trim(), description: line.description.trim() })),
        message,
        valid_days: validDays,
      }),
    )
  }

  const linesError = error?.fieldErrors.lines

  return (
    <form className="quotation-form" onSubmit={handleSubmit} noValidate>
      <p className="muted">Fill in the lines that apply. Leave the others empty. The customer sees each line and the total.</p>
      {error && !linesError && <Alert tone="error">{error.message}</Alert>}

      <div className="quote-lines" role="group" aria-label="Price lines">
        {lines.map((line, index) => {
          const meta = LINE_KINDS.find((k) => k.kind === line.kind)!
          return (
            <div className="quote-line" key={index}>
              <label className="quote-line-label" htmlFor={`line-amount-${index}`}>
                {meta.label}
                <small>{meta.hint}</small>
              </label>
              <input
                aria-label={`${meta.label} details`}
                placeholder="Details (optional)"
                value={line.description}
                maxLength={120}
                onChange={(e) => update(index, { description: e.target.value })}
              />
              <div className="quote-amount">
                <span aria-hidden="true">₹</span>
                <input
                  id={`line-amount-${index}`}
                  type="number"
                  min={0}
                  step="0.01"
                  inputMode="decimal"
                  placeholder="0"
                  value={line.amount}
                  onChange={(e) => update(index, { amount: e.target.value })}
                />
              </div>
              {line.kind === 'OTHER' && (
                <button
                  type="button"
                  className="button button-small button-ghost"
                  aria-label="Remove this line"
                  onClick={() => setLines((current) => current.filter((_, i) => i !== index))}
                >
                  Remove
                </button>
              )}
            </div>
          )
        })}
      </div>
      {lines.length < 10 && (
        <button
          type="button"
          className="button button-small button-secondary"
          onClick={() => setLines((current) => [...current, { kind: 'OTHER', description: '', amount: '' }])}
        >
          Add another line
        </button>
      )}
      {linesError && (
        <p className="field-error" role="alert">
          {linesError}
        </p>
      )}

      <p className="quote-total">
        Total <strong>{formatPrice(total)}</strong>
      </p>

      <TextAreaField
        label="Message to the customer (optional)"
        name="message"
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        maxLength={1000}
        rows={3}
        hint="What is included, timing, anything they should know."
      />

      <div className="field">
        <label htmlFor="quote-validity">Valid for</label>
        <select id="quote-validity" value={validDays} onChange={(e) => setValidDays(Number(e.target.value))}>
          {VALIDITY.map((days) => (
            <option key={days} value={days}>
              {days} days
            </option>
          ))}
        </select>
      </div>

      <p className="muted">You can send one quotation per request, so check it before sending.</p>
      <button type="submit" className="button" disabled={submitting || total <= 0}>
        {submitting ? 'Sending…' : `Send quotation (${formatPrice(total)})`}
      </button>
    </form>
  )
}
