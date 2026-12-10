import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField, TextAreaField } from '../components/FormField'
import { OrderLines } from '../components/OrderLines'
import { PageLoader } from '../components/PageLoader'
import { ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { getCheckoutSummary, placeOrder } from '../services/orders'
import type { Fulfilment } from '../types/catalog'
import type { CheckoutSource, CheckoutSummary, DeliveryAddress } from '../types/orders'
import { fulfilmentLabel } from '../utils/format'

/** ?listing=slug&qty=2 (Buy/Book now) · ?creator=slug (cart) · ?quotation=id (accepted quotation). */
function useCheckoutSource(): CheckoutSource {
  const [params] = useSearchParams()
  const listing = params.get('listing')
  if (listing) return { listing, quantity: Math.max(1, Number(params.get('qty')) || 1) }
  const creator = params.get('creator')
  if (creator) return { creator }
  return { quotation: params.get('quotation') ?? '' }
}

function kindOf(summary: CheckoutSummary) {
  return summary.lines.some((line) => line.listing?.listing_type === 'SERVICE') ? 'SERVICE' : 'PRODUCT'
}

const ADDRESS_FIELDS: {
  name: keyof DeliveryAddress
  label: string
  autoComplete: string
  required?: boolean
}[] = [
  { name: 'contact_name', label: 'Name', autoComplete: 'name', required: true },
  {
    name: 'contact_phone',
    label: 'Phone number',
    autoComplete: 'tel',
    required: true,
  },
  {
    name: 'address_line',
    label: 'House / flat, street',
    autoComplete: 'street-address',
    required: true,
  },
  { name: 'area', label: 'Area / locality', autoComplete: 'address-level3' },
  {
    name: 'city',
    label: 'City',
    autoComplete: 'address-level2',
    required: true,
  },
  {
    name: 'pincode',
    label: 'Pincode',
    autoComplete: 'postal-code',
    required: true,
  },
]

export function CheckoutPage() {
  const source = useCheckoutSource()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [chosen, setChosen] = useState<Fulfilment | null>(null)
  const [address, setAddress] = useState<DeliveryAddress>({
    contact_name: [user?.first_name, user?.last_name].filter(Boolean).join(' '),
    contact_phone: user?.phone ?? '',
    address_line: '',
    area: '',
    city: '',
    pincode: '',
  })
  const [note, setNote] = useState('')
  const { submitting, error: submitError, run } = useSubmit()

  const {
    data: summary,
    error,
    reload,
  } = useAsync(`checkout:${JSON.stringify(source)}:${chosen}`, () => getCheckoutSummary(source, chosen))

  if (error && !summary) {
    return (
      <section className="page narrow-page">
        <h1>Checkout</h1>
        <ErrorState message={error.message} onRetry={reload} />
        <p>
          <Link to="/orders">My orders</Link> · <Link to="/cart">Cart</Link>
        </p>
      </section>
    )
  }
  if (!summary) return <PageLoader />

  // The API picks the option itself when there is only one.
  const fulfilment = chosen ?? summary.fulfilment
  const kind = kindOf(summary)
  const showAddress = summary.needs_address
  const fieldErrors = submitError?.fieldErrors ?? {}

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!fulfilment) return
    const order = await run(() =>
      placeOrder({
        ...source,
        fulfilment,
        note,
        ...(showAddress ? address : {}),
      }),
    )
    if (order) navigate(`/orders/${order.id}`, { replace: true })
  }

  return (
    <section className="page checkout">
      <h1>Checkout</h1>
      <p className="lead">
        From <Link to={`/c/${summary.creator.slug}`}>{summary.creator.display_name}</Link>
        {summary.creator_area && <span className="muted"> · {summary.creator_area}</span>}
        {summary.quotation && <> · for “{summary.quotation.title}”</>}
      </p>

      <form className="checkout-grid" onSubmit={submit} noValidate>
        <div className="stack">
          <fieldset className="card checkout-section">
            <legend>
              {kind === 'SERVICE' ? 'How should the service be provided?' : 'How would you like to get it?'}
            </legend>
            {summary.fulfilment_options.map((option) => (
              <label key={option} className="radio-option">
                <input
                  type="radio"
                  name="fulfilment"
                  value={option}
                  checked={fulfilment === option}
                  onChange={() => setChosen(option)}
                />
                {fulfilmentLabel(option, kind)}
              </label>
            ))}
            {fieldErrors.fulfilment && <p className="field-error">{fieldErrors.fulfilment}</p>}
            {fulfilment === 'pickup' && (
              <p className="muted">
                The creator is in {summary.creator_area || 'your area'}. You'll see their contact details once you've
                paid.
              </p>
            )}
          </fieldset>

          {showAddress && (
            <fieldset className="card checkout-section">
              <legend>{fulfilment === 'creator_travel' ? 'Where should the creator come?' : 'Delivery address'}</legend>
              <p className="muted">Shared with the creator only after you pay.</p>
              <div className="field-row">
                {ADDRESS_FIELDS.map((field) => (
                  <FormField
                    key={field.name}
                    label={field.required ? field.label : `${field.label} (optional)`}
                    name={field.name}
                    autoComplete={field.autoComplete}
                    inputMode={field.name === 'pincode' || field.name === 'contact_phone' ? 'numeric' : undefined}
                    value={address[field.name]}
                    error={fieldErrors[field.name]}
                    onChange={(event) =>
                      setAddress({
                        ...address,
                        [field.name]: event.target.value,
                      })
                    }
                  />
                ))}
              </div>
            </fieldset>
          )}

          <div className="card checkout-section">
            <TextAreaField
              label="Note to the creator (optional)"
              rows={3}
              maxLength={1000}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              hint="Sizes, colours, timing… Keep contact details for after payment."
            />
          </div>
        </div>

        <aside className="card checkout-summary" aria-label="Order summary">
          <h2>Order summary</h2>
          <OrderLines lines={summary.lines} platformFee={summary.platform_fee} total={summary.total} />
          {!fulfilment && <p className="muted">Choose an option to see any delivery or travel charge.</p>}
          {submitError && !Object.keys(fieldErrors).length && <Alert tone="error">{submitError.message}</Alert>}
          {submitError && Object.keys(fieldErrors).length > 0 && (
            <Alert tone="error">Please correct the highlighted fields.</Alert>
          )}
          <button type="submit" className="button button-large button-block" disabled={!fulfilment || submitting}>
            {submitting ? 'Placing order…' : 'Place order'}
          </button>
          <p className="muted checkout-note">
            Next you pay. <strong>Payments are in test mode</strong>: no real money is taken yet.
          </p>
        </aside>
      </form>
    </section>
  )
}
