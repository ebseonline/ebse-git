import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { TextAreaField } from '../components/FormField'
import { OrderLines } from '../components/OrderLines'
import { PageLoader } from '../components/PageLoader'
import { ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useSubmit } from '../hooks/useSubmit'
import { getOrder, orderAction, payInTestMode } from '../services/orders'
import type { Order, OrderStatus } from '../types/orders'
import { formatPrice, fulfilmentLabel } from '../utils/format'
import { formatDate, ORDER_STATUS } from '../utils/marketplace'
import { NotFoundPage } from './NotFoundPage'

const EVENT_TEXT: Record<OrderStatus, string> = {
  AWAITING_PAYMENT: 'Order placed',
  PAID: 'Paid',
  IN_PROGRESS: 'Work started',
  DELIVERED: 'Delivered / ready',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
  PROBLEM_REPORTED: 'Problem reported',
}

const BY_TEXT = { customer: 'customer', creator: 'creator', ebse: 'EBSE' }

/** Test mode: the customer chooses whether the payment succeeds. */
function TestPayment({ order, onPaid }: { order: Order; onPaid: (order: Order) => void }) {
  const { submitting, error, run } = useSubmit()
  const pay = async (outcome: 'success' | 'failure') => {
    const updated = await run(() => payInTestMode(order.id, outcome))
    if (updated) onPaid(updated)
  }
  const failed = order.payment?.status === 'FAILED'
  return (
    <section className="card pay-box" aria-labelledby="pay-title">
      <h2 id="pay-title">Pay {formatPrice(order.total)}</h2>
      <Alert tone="warning">
        <strong>Test mode.</strong> EBSE hasn't connected a payment provider yet, so no real money is taken. Use these
        buttons to try the order flow.
      </Alert>
      {failed && <Alert tone="error">Payment didn't go through: {order.payment?.failure_reason}</Alert>}
      {error && <Alert tone="error">{error.message}</Alert>}
      <div className="listing-actions">
        <button type="button" className="button button-large" disabled={submitting} onClick={() => pay('success')}>
          {submitting ? 'Paying…' : `Pay ${formatPrice(order.total)} (test)`}
        </button>
        <button type="button" className="button button-secondary" disabled={submitting} onClick={() => pay('failure')}>
          Try a failed payment
        </button>
      </div>
    </section>
  )
}

type FormAction = 'cancel' | 'report_problem'

function ReasonForm({
  action,
  onDone,
  onClose,
  order,
}: {
  action: FormAction
  order: Order
  onDone: (order: Order) => void
  onClose: () => void
}) {
  const [text, setText] = useState('')
  const { submitting, error, run } = useSubmit()
  const isCancel = action === 'cancel'
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const updated = await run(() => orderAction(order.id, action, isCancel ? { reason: text } : { note: text }))
    if (updated) onDone(updated)
  }
  return (
    <form className="card order-form" onSubmit={submit}>
      <TextAreaField
        label={isCancel ? 'Why are you cancelling? (optional)' : 'What went wrong?'}
        value={text}
        maxLength={isCancel ? 300 : 1000}
        rows={3}
        required={!isCancel}
        error={error?.fieldErrors.note ?? error?.fieldErrors.reason}
        hint={
          isCancel
            ? order.status === 'PAID'
              ? 'The payment is refunded to the customer.'
              : undefined
            : 'EBSE staff will look into it and contact you both.'
        }
        onChange={(event) => setText(event.target.value)}
      />
      {error && !error.fieldErrors.note && <Alert tone="error">{error.message}</Alert>}
      <div className="listing-actions">
        <button type="submit" className="button" disabled={submitting}>
          {isCancel ? 'Cancel order' : 'Report problem'}
        </button>
        <button type="button" className="button button-ghost" onClick={onClose}>
          Keep order
        </button>
      </div>
    </form>
  )
}

function Actions({ order, onChange }: { order: Order; onChange: (order: Order) => void }) {
  const [form, setForm] = useState<FormAction | null>(null)
  const { submitting, error, run } = useSubmit()
  const has = (action: Order['actions'][number]) => order.actions.includes(action)

  const step = async (action: 'start' | 'deliver' | 'complete', confirmText: string) => {
    if (!window.confirm(confirmText)) return
    const updated = await run(() => orderAction(order.id, action))
    if (updated) onChange(updated)
  }

  if (form) {
    return (
      <ReasonForm
        action={form}
        order={order}
        onClose={() => setForm(null)}
        onDone={(updated) => {
          setForm(null)
          onChange(updated)
        }}
      />
    )
  }
  const buttons = [
    has('start') && (
      <button
        key="start"
        type="button"
        className="button"
        disabled={submitting}
        onClick={() => step('start', 'Start work on this order?')}
      >
        Start work
      </button>
    ),
    has('deliver') && (
      <button
        key="deliver"
        type="button"
        className="button"
        disabled={submitting}
        onClick={() => step('deliver', 'Mark this order as delivered / ready? The customer will be asked to confirm.')}
      >
        Mark delivered / ready
      </button>
    ),
    has('complete') && (
      <button
        key="complete"
        type="button"
        className="button"
        disabled={submitting}
        onClick={() => step('complete', 'Confirm you received everything and the order is complete?')}
      >
        Confirm it's complete
      </button>
    ),
    has('report_problem') && (
      <button key="problem" type="button" className="button button-secondary" onClick={() => setForm('report_problem')}>
        Report a problem
      </button>
    ),
    has('cancel') && (
      <button key="cancel" type="button" className="button button-ghost" onClick={() => setForm('cancel')}>
        Cancel order
      </button>
    ),
  ].filter(Boolean)
  if (buttons.length === 0) return null
  return (
    <>
      <div className="listing-actions">{buttons}</div>
      {error && <Alert tone="error">{error.message}</Alert>}
    </>
  )
}

function NextStep({ order }: { order: Order }) {
  const customer = order.my_role === 'customer'
  switch (order.status) {
    case 'PAID':
      return (
        <p>{customer ? 'The creator will start soon. We will email you.' : 'Start the work when you are ready.'}</p>
      )
    case 'IN_PROGRESS':
      return (
        <p>
          {customer ? 'The creator is working on your order.' : 'Mark it delivered / ready when the customer has it.'}
        </p>
      )
    case 'DELIVERED':
      return (
        <p>
          {customer
            ? 'Please confirm the order is complete, or report a problem.'
            : 'Waiting for the customer to confirm.'}
          {order.auto_complete_at && ` It completes automatically on ${formatDate(order.auto_complete_at)}.`}
        </p>
      )
    case 'PROBLEM_REPORTED':
      return <p>EBSE staff are looking into the problem and will contact you.</p>
    case 'CANCELLED':
      return (
        <p>
          {order.cancel_reason ? `Reason: ${order.cancel_reason}. ` : ''}
          {order.payment?.status === 'REFUNDED' ? 'The payment was refunded.' : ''}
        </p>
      )
    default:
      return null
  }
}

export function OrderDetailPage() {
  const { id = '' } = useParams()
  const { data, error, reload } = useAsync(`order:${id}`, () => getOrder(id))
  const [updated, setUpdated] = useState<Order | null>(null)

  if (error?.status === 404) return <NotFoundPage />
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  const order = updated?.id === id ? updated : data
  if (!order) return <PageLoader />

  const customer = order.my_role === 'customer'
  const status = ORDER_STATUS[order.status]
  const kind = order.lines.some((line) => line.listing?.listing_type === 'SERVICE') ? 'SERVICE' : 'PRODUCT'
  const backLink = customer ? '/orders' : '/creator/orders'

  return (
    <section className="page order-detail">
      <p>
        <Link to={backLink}>← {customer ? 'My orders' : 'Orders received'}</Link>
      </p>
      <div className="page-heading">
        <h1>Order {order.number}</h1>
        <span className={`tag ${status.tone}`}>{customer ? status.customer : status.creator}</span>
      </div>
      <p className="lead">
        {customer ? (
          <>
            From <Link to={`/c/${order.creator.slug}`}>{order.creator.display_name}</Link>
          </>
        ) : (
          <>For {order.customer_name}</>
        )}
        {' · placed '}
        {formatDate(order.created_at)}
        {order.quotation && (
          <>
            {' · quotation for '}
            {customer ? (
              <Link to={`/needs/${order.quotation.requirement_id}`}>“{order.quotation.title}”</Link>
            ) : (
              `“${order.quotation.title}”`
            )}
          </>
        )}
      </p>

      <div className="checkout-grid">
        <div className="stack">
          {order.actions.includes('pay') && <TestPayment order={order} onPaid={setUpdated} />}
          <NextStep order={order} />
          <Actions order={order} onChange={setUpdated} />

          <section className="card" aria-labelledby="delivery-title">
            <h2 id="delivery-title">{kind === 'SERVICE' ? 'How it is provided' : 'Delivery'}</h2>
            <p>{fulfilmentLabel(order.fulfilment, kind)}</p>
            {order.address ? (
              <address className="order-address">
                {order.address.contact_name}
                <br />
                {order.address.address_line}
                <br />
                {[order.address.area, order.address.city, order.address.pincode].filter(Boolean).join(', ')}
                <br />
                {order.address.contact_phone}
              </address>
            ) : (
              !customer &&
              ['creator_delivery', 'creator_travel', 'courier'].includes(order.fulfilment) && (
                <p className="muted">The address is shown once the order is paid.</p>
              )
            )}
            {order.note && (
              <p>
                <strong>Note from the customer:</strong> {order.note}
              </p>
            )}
            {order.problem_note && (
              <p>
                <strong>Problem reported:</strong> {order.problem_note}
              </p>
            )}
          </section>

          <section className="card" aria-labelledby="contact-title">
            <h2 id="contact-title">{customer ? 'Creator' : 'Customer'}</h2>
            {order.contact ? (
              <p>
                {order.contact.name}
                <br />
                <a href={`mailto:${order.contact.email}`}>{order.contact.email}</a>
                {order.contact.phone && (
                  <>
                    <br />
                    <a href={`tel:${order.contact.phone}`}>{order.contact.phone}</a>
                  </>
                )}
              </p>
            ) : (
              <p className="muted">
                {order.status === 'CANCELLED'
                  ? 'Contact details are not shared for cancelled orders.'
                  : 'Contact details are shared once the order is paid.'}
              </p>
            )}
            <Link to="/messages">Open messages</Link>
          </section>

          <section className="card" aria-labelledby="history-title">
            <h2 id="history-title">History</h2>
            <ol className="order-timeline">
              {order.events.map((event, index) => (
                <li key={index}>
                  <strong>{EVENT_TEXT[event.to_status]}</strong>
                  <span className="muted">
                    {' · '}
                    {formatDate(event.created_at)} · by {event.by === order.my_role ? 'you' : BY_TEXT[event.by]}
                  </span>
                  {event.note && event.to_status !== 'PAID' && <small>{event.note}</small>}
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="card checkout-summary" aria-label="Order summary">
          <h2>Summary</h2>
          <OrderLines lines={order.lines} platformFee={order.platform_fee} total={order.total} />
          {!customer && (
            <p className="muted">You receive {formatPrice(order.subtotal)}. EBSE's fee is paid by the customer.</p>
          )}
          {order.payment?.is_test && order.payment.status !== 'FAILED' && (
            <p className="muted">Test payment · no real money moved.</p>
          )}
        </aside>
      </div>
    </section>
  )
}
