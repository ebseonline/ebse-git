import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField, TextAreaField } from '../components/FormField'
import { PageLoader } from '../components/PageLoader'
import { useAsync } from '../hooks/useAsync'
import { usePlace } from '../hooks/usePlace'
import { useSubmit } from '../hooks/useSubmit'
import { getCategories, getListing } from '../services/catalog'
import { createRequest } from '../services/marketplace'
import type { ListingDetail } from '../types/catalog'
import type { RequestInput } from '../types/marketplace'

interface FormState {
  category: string
  title: string
  description: string
  city: string
  area: string
  pincode: string
  useLocation: boolean
  is_remote_ok: boolean
  needed_by: string
  duration: string
  budget: string
}

const today = () => new Date().toISOString().slice(0, 10)

function initial(listing: ListingDetail | undefined, city: string): FormState {
  const isProduct = listing?.listing_type === 'PRODUCT'
  return {
    category: '',
    title: listing ? `${isProduct ? 'Customise' : 'Quote for'}: ${listing.title}`.slice(0, 120) : '',
    description: '',
    city,
    area: '',
    pincode: '',
    useLocation: false,
    is_remote_ok: false,
    needed_by: '',
    duration: '',
    budget: '',
  }
}

function RequestForm({ listing }: { listing?: ListingDetail }) {
  const navigate = useNavigate()
  const { place, locateMe } = usePlace()
  const categories = useAsync('categories', getCategories)
  const [form, setForm] = useState<FormState>(() => initial(listing, place.mode === 'city' ? place.city : ''))
  const [locating, setLocating] = useState(false)
  const [locationProblem, setLocationProblem] = useState<string | null>(null)
  const { submitting, error, run } = useSubmit()
  const errors = error?.fieldErrors ?? {}
  const isProduct = listing?.listing_type === 'PRODUCT'

  const update = (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))

  const toggleLocation = async () => {
    if (form.useLocation) {
      setForm((current) => ({ ...current, useLocation: false }))
      return
    }
    if (place.mode !== 'near') {
      setLocating(true)
      setLocationProblem(null)
      try {
        await locateMe()
      } catch (problem) {
        setLocationProblem(problem instanceof Error ? problem.message : 'Could not get your location.')
        setLocating(false)
        return
      }
      setLocating(false)
    }
    setForm((current) => ({ ...current, useLocation: true }))
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const point = form.useLocation && place.mode === 'near' ? { latitude: place.lat, longitude: place.lng } : {}
    const input: RequestInput = {
      ...(listing ? { listing: listing.slug } : { category: form.category || null }),
      title: form.title,
      description: form.description,
      city: form.city,
      area: form.area,
      pincode: form.pincode,
      is_remote_ok: form.is_remote_ok,
      needed_by: form.needed_by || null,
      duration: form.duration,
      budget: form.budget.trim() || null,
      ...point,
    }
    const created = await run(() => createRequest(input))
    if (created) navigate(`/needs/${created.id}`, { replace: true, state: { created: true } })
  }

  return (
    <form className="creator-form" onSubmit={handleSubmit} noValidate>
      {error && (
        <Alert tone="error">{Object.keys(errors).length ? 'Please correct the highlighted fields.' : error.message}</Alert>
      )}
      {errors.listing && <Alert tone="error">{errors.listing}</Alert>}

      <fieldset>
        <legend>What do you need?</legend>
        {!listing && (
          <div className="field">
            <label htmlFor="request-category">Category</label>
            <select id="request-category" name="category" value={form.category} onChange={update} aria-invalid={errors.category ? true : undefined}>
              <option value="">Choose a category</option>
              {(categories.data ?? []).map((category) => (
                <optgroup key={category.slug} label={category.name}>
                  <option value={category.slug}>{category.children.length ? `Any ${category.name}` : category.name}</option>
                  {category.children.map((child) => (
                    <option key={child.slug} value={child.slug}>
                      {child.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
            {errors.category && <p className="field-error">{errors.category}</p>}
          </div>
        )}
        <FormField label="Short title" name="title" value={form.title} onChange={update} error={errors.title} maxLength={120} hint='For example: "Birthday photographer for 2 hours".' required />
        <TextAreaField
          label="Details"
          name="description"
          value={form.description}
          onChange={update}
          error={errors.description}
          maxLength={3000}
          rows={5}
          hint={
            isProduct
              ? 'What should be changed: size, colour, text, packaging, quantity…'
              : 'Describe what you need, the occasion, number of people, style…'
          }
          required
        />
      </fieldset>

      <fieldset>
        <legend>Where</legend>
        <div className="field-row">
          <FormField label="City" name="city" value={form.city} onChange={update} error={errors.city} />
          <FormField label="Area / locality (optional)" name="area" value={form.area} onChange={update} error={errors.area} />
          <FormField label="Pincode (optional)" name="pincode" inputMode="numeric" maxLength={6} value={form.pincode} onChange={update} error={errors.pincode} />
        </div>
        <label className="checkbox">
          <input type="checkbox" checked={form.useLocation} onChange={toggleLocation} disabled={locating} />
          <span>
            <strong>{locating ? 'Finding you…' : 'Use my current location'}</strong>
            <small>Helps nearby creators find your request. Only an approximate distance is shared, never your exact location.</small>
          </span>
        </label>
        {locationProblem && <p className="field-error">{locationProblem}</p>}
        <label className="checkbox">
          <input type="checkbox" checked={form.is_remote_ok} onChange={() => setForm((c) => ({ ...c, is_remote_ok: !c.is_remote_ok }))} />
          <span>
            <strong>It can be done online or shipped</strong>
            <small>Creators anywhere can send you a quotation.</small>
          </span>
        </label>
      </fieldset>

      <fieldset>
        <legend>When and budget</legend>
        <div className="field-row">
          <FormField label="Needed by (optional)" name="needed_by" type="date" min={today()} value={form.needed_by} onChange={update} error={errors.needed_by} />
          <FormField label="Duration (optional)" name="duration" value={form.duration} onChange={update} error={errors.duration} maxLength={60} hint="For example: 3 hours" />
          <FormField label="Budget in ₹ (optional)" name="budget" type="number" min={1} inputMode="numeric" value={form.budget} onChange={update} error={errors.budget} />
        </div>
      </fieldset>

      <p className="muted">
        {listing
          ? 'Only this creator sees your request. They will reply with a quotation in your messages.'
          : 'Verified creators who offer this near you can see your request and send quotations. Your contact details are never shown. Requests stay open for up to 14 days.'}
      </p>
      <button type="submit" className="button button-large" disabled={submitting}>
        {submitting ? 'Sending…' : listing ? 'Send request' : 'Post request'}
      </button>
    </form>
  )
}

export function NewRequestPage() {
  const [params] = useSearchParams()
  const listingSlug = params.get('listing')
  const listing = useAsync(`request-listing:${listingSlug}`, () =>
    listingSlug ? getListing(listingSlug) : Promise.resolve(undefined),
  )

  if (listingSlug && !listing.data && !listing.error) return <PageLoader />
  const target = listing.data

  return (
    <section className="page narrow-page">
      <p>
        <Link to={target ? `/l/${target.slug}` : '/needs'}>← Back</Link>
      </p>
      <h1>{target ? (target.listing_type === 'PRODUCT' ? 'Ask for a customised version' : 'Request a quote') : 'Post a request'}</h1>
      {listing.error && <Alert tone="error">That listing isn't available. You can still post a general request.</Alert>}
      {target && (
        <p className="lead">
          To <strong>{target.creator.display_name}</strong> about “{target.title}”.
        </p>
      )}
      <RequestForm key={target?.slug ?? 'general'} listing={target} />
    </section>
  )
}
