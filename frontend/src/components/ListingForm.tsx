import { useState, type ChangeEvent, type FormEvent } from 'react'

import { useAsync } from '../hooks/useAsync'
import { useSubmit } from '../hooks/useSubmit'
import { addCategory, getCategories } from '../services/catalog'
import type { FulfilmentFlags, ListingInput, ListingType, MyListing, PricingUnit, Subcategory } from '../types/catalog'
import { Alert } from './Alert'
import { FormField, TextAreaField } from './FormField'

/** Select value for "My category isn't listed". */
const NEW_CATEGORY = '+new'

type FulfilmentName = keyof FulfilmentFlags

/** The options that make sense for each type; the API enforces the same rule. */
const FULFILMENT: Record<ListingType, { name: FulfilmentName; label: string; hint: string }[]> = {
  PRODUCT: [
    { name: 'offers_pickup', label: 'Pickup', hint: 'Customers collect from you' },
    { name: 'offers_creator_delivery', label: 'I deliver', hint: 'You deliver to the customer' },
    { name: 'offers_courier', label: 'Courier', hint: 'Shipped by courier' },
  ],
  SERVICE: [
    { name: 'offers_creator_travel', label: 'I travel to the customer', hint: 'Within your service radius' },
    { name: 'offers_pickup', label: 'At my place', hint: 'Customers come to you' },
    { name: 'offers_online', label: 'Online / remote', hint: 'Delivered digitally or over a call' },
  ],
}

interface FormState extends FulfilmentFlags {
  category: string
  title: string
  description: string
  price: string
  // product
  quantity: string
  delivery_charge: string
  preparation_days: string
  is_customisable: boolean
  customisation_details: string
  // service
  pricing_unit: PricingUnit
  travel_charge: string
  expected_duration: string
  experience_years: string
}

function initialState(listing?: MyListing): FormState {
  return {
    category: listing?.category.slug ?? '',
    title: listing?.title ?? '',
    description: listing?.description ?? '',
    price: listing?.price ?? '',
    offers_pickup: listing?.offers_pickup ?? false,
    offers_creator_delivery: listing?.offers_creator_delivery ?? false,
    offers_creator_travel: listing?.offers_creator_travel ?? false,
    offers_courier: listing?.offers_courier ?? false,
    offers_online: listing?.offers_online ?? false,
    quantity: listing?.product?.quantity.toString() ?? '1',
    delivery_charge: listing?.product?.delivery_charge ?? '',
    preparation_days: listing?.product?.preparation_days?.toString() ?? '',
    is_customisable: listing?.product?.is_customisable ?? false,
    customisation_details: listing?.product?.customisation_details ?? '',
    pricing_unit: listing?.service?.pricing_unit ?? 'FIXED',
    travel_charge: listing?.service?.travel_charge ?? '',
    expected_duration: listing?.service?.expected_duration ?? '',
    experience_years: listing?.service?.experience_years?.toString() ?? '',
  }
}

const orNull = (value: string) => (value.trim() === '' ? null : value.trim())

function toInput(form: FormState, type: ListingType): ListingInput {
  const allowed = new Set(FULFILMENT[type].map((option) => option.name))
  const flag = (name: FulfilmentName) => allowed.has(name) && form[name]
  const common: ListingInput = {
    category: form.category,
    title: form.title,
    description: form.description,
    price: form.price,
    offers_pickup: flag('offers_pickup'),
    offers_creator_delivery: flag('offers_creator_delivery'),
    offers_creator_travel: flag('offers_creator_travel'),
    offers_courier: flag('offers_courier'),
    offers_online: flag('offers_online'),
  }
  if (type === 'PRODUCT') {
    return {
      ...common,
      product: {
        quantity: form.quantity,
        delivery_charge: orNull(form.delivery_charge),
        preparation_days: orNull(form.preparation_days),
        is_customisable: form.is_customisable,
        customisation_details: form.is_customisable ? form.customisation_details : '',
      },
    }
  }
  return {
    ...common,
    service: {
      pricing_unit: form.pricing_unit,
      travel_charge: orNull(form.travel_charge),
      expected_duration: form.expected_duration,
      experience_years: orNull(form.experience_years),
    },
  }
}

interface Props {
  type: ListingType
  listing?: MyListing
  submitLabel: string
  onSave: (input: ListingInput) => Promise<MyListing>
}

export function ListingForm({ type, listing, submitLabel, onSave }: Props) {
  const [form, setForm] = useState<FormState>(() => initialState(listing))
  const [saved, setSaved] = useState(false)
  const { submitting, error, run } = useSubmit()
  const categories = useAsync('categories', getCategories)
  const [added, setAdded] = useState<Subcategory[]>([])
  const [newCategory, setNewCategory] = useState('')
  const [unfinished, setUnfinished] = useState(false)
  const adding = useSubmit()
  const isProduct = type === 'PRODUCT'
  const errors = error?.fieldErrors ?? {}
  const detail = (name: string) => errors[`${isProduct ? 'product' : 'service'}.${name}`]

  const update = (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    setSaved(false)
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }
  const toggle = (name: FulfilmentName | 'is_customisable') => {
    setSaved(false)
    setForm((current) => ({ ...current, [name]: !current[name] }))
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setUnfinished(form.category === NEW_CATEGORY)
    if (form.category === NEW_CATEGORY) return
    const result = await run(() => onSave(toInput(form, type)))
    if (result) setSaved(true)
  }

  const handleAddCategory = async () => {
    const category = await adding.run(() => addCategory(newCategory, type))
    if (!category) return
    setAdded((current) => [...current, category])
    setForm((current) => ({ ...current, category: category.slug }))
    setNewCategory('')
    setUnfinished(false)
  }

  const usable = (categories.data ?? []).filter((category) => category.kind === 'BOTH' || category.kind === type)
  const listed = new Set(usable.flatMap((category) => [category.slug, ...category.children.map((child) => child.slug)]))
  const hasFieldErrors = Object.keys(errors).length > 0

  return (
    <form onSubmit={handleSubmit} noValidate className="creator-form">
      {saved && <Alert tone="success">Saved.</Alert>}
      {error && <Alert tone="error">{hasFieldErrors ? 'Please correct the highlighted fields.' : error.message}</Alert>}

      <fieldset>
        <legend>{isProduct ? 'The product' : 'The service'}</legend>
        <div className="field">
          <label htmlFor="listing-category">Category</label>
          <select
            id="listing-category"
            name="category"
            value={form.category}
            onChange={update}
            aria-invalid={errors.category ? true : undefined}
            required
          >
            <option value="">Choose a category</option>
            {usable.map((category) =>
              category.children.length === 0 ? (
                <option key={category.slug} value={category.slug}>
                  {category.name}
                </option>
              ) : (
                <optgroup key={category.slug} label={category.name}>
                  {category.children.map((child) => (
                    <option key={child.slug} value={child.slug}>
                      {child.name}
                    </option>
                  ))}
                </optgroup>
              ),
            )}
            {added
              .filter((category) => !listed.has(category.slug))
              .map((category) => (
                <option key={category.slug} value={category.slug}>
                  {category.name}
                </option>
              ))}
            <option value={NEW_CATEGORY}>My category isn’t listed: add new…</option>
          </select>
          {errors.category && <p className="field-error">{errors.category}</p>}
          {categories.error && <p className="field-error">{categories.error.message}</p>}
        </div>
        {form.category === NEW_CATEGORY && (
          <div className="new-category">
            <FormField
              label="New category name"
              name="new-category"
              value={newCategory}
              onChange={(event) => setNewCategory(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter') return
                event.preventDefault() // Enter adds the category instead of saving the listing
                if (newCategory.trim() && !adding.submitting) void handleAddCategory()
              }}
              error={
                adding.error
                  ? (adding.error.fieldErrors.name ?? adding.error.message)
                  : unfinished
                    ? 'Add this category first, or choose one from the list.'
                    : undefined
              }
              hint="Everyone on EBSE will see it, so keep it short and general, like “Pottery”."
              maxLength={50}
            />
            <button
              type="button"
              className="button button-secondary"
              onClick={() => void handleAddCategory()}
              disabled={adding.submitting || !newCategory.trim()}
            >
              {adding.submitting ? 'Adding…' : 'Add category'}
            </button>
          </div>
        )}
        <FormField
          label={isProduct ? 'Product name' : 'Service name'}
          name="title"
          value={form.title}
          onChange={update}
          error={errors.title}
          maxLength={120}
          required
        />
        <TextAreaField
          label="Description"
          name="description"
          value={form.description}
          onChange={update}
          error={errors.description}
          maxLength={5000}
          rows={6}
          hint={
            isProduct
              ? 'Materials, size, what is included, care instructions…'
              : 'What you do, what is included, your previous work…'
          }
          required
        />
      </fieldset>

      <fieldset>
        <legend>Price</legend>
        <div className="field-row">
          <FormField
            label={isProduct ? 'Price (₹)' : 'Starting price (₹)'}
            name="price"
            type="number"
            min={1}
            step="0.01"
            inputMode="decimal"
            value={form.price}
            onChange={update}
            error={errors.price}
            required
          />
          {isProduct ? (
            <FormField
              label="Quantity available"
              name="quantity"
              type="number"
              min={0}
              inputMode="numeric"
              value={form.quantity}
              onChange={update}
              error={detail('quantity')}
              hint="0 shows the product as out of stock."
            />
          ) : (
            <div className="field">
              <label htmlFor="listing-pricing-unit">Charged</label>
              <select id="listing-pricing-unit" name="pricing_unit" value={form.pricing_unit} onChange={update}>
                <option value="FIXED">Per job (fixed)</option>
                <option value="PER_HOUR">Per hour</option>
                <option value="PER_DAY">Per day</option>
              </select>
              {detail('pricing_unit') && <p className="field-error">{detail('pricing_unit')}</p>}
            </div>
          )}
        </div>
      </fieldset>

      <fieldset>
        <legend>{isProduct ? 'How customers get it' : 'How you provide it'}</legend>
        <div className="checkbox-grid">
          {FULFILMENT[type].map((option) => (
            <label key={option.name} className="checkbox">
              <input type="checkbox" checked={form[option.name]} onChange={() => toggle(option.name)} />
              <span>
                <strong>{option.label}</strong>
                <small>{option.hint}</small>
              </span>
            </label>
          ))}
        </div>
        {errors.fulfilment && <p className="field-error">{errors.fulfilment}</p>}
        <div className="field-row field-row-spaced">
          {isProduct ? (
            <>
              <FormField
                label="Delivery charge (₹, optional)"
                name="delivery_charge"
                type="number"
                min={0}
                step="0.01"
                value={form.delivery_charge}
                onChange={update}
                error={detail('delivery_charge')}
              />
              <FormField
                label="Days to prepare (optional)"
                name="preparation_days"
                type="number"
                min={0}
                value={form.preparation_days}
                onChange={update}
                error={detail('preparation_days')}
                hint="0 if it is ready now."
              />
            </>
          ) : (
            <>
              <FormField
                label="Travel charge (₹, optional)"
                name="travel_charge"
                type="number"
                min={0}
                step="0.01"
                value={form.travel_charge}
                onChange={update}
                error={detail('travel_charge')}
              />
              <FormField
                label="Typical duration (optional)"
                name="expected_duration"
                value={form.expected_duration}
                onChange={update}
                error={detail('expected_duration')}
                maxLength={60}
                hint="For example: 2–3 hours, 1 week."
              />
            </>
          )}
        </div>
      </fieldset>

      {isProduct ? (
        <fieldset>
          <legend>Customisation</legend>
          <label className="checkbox">
            <input type="checkbox" checked={form.is_customisable} onChange={() => toggle('is_customisable')} />
            <span>
              <strong>This product can be customised</strong>
              <small>Size, colour, text, packaging and similar changes on request</small>
            </span>
          </label>
          {form.is_customisable && (
            <TextAreaField
              label="What can be customised? (optional)"
              name="customisation_details"
              value={form.customisation_details}
              onChange={update}
              error={detail('customisation_details')}
              maxLength={1000}
              rows={3}
            />
          )}
        </fieldset>
      ) : (
        <fieldset>
          <legend>Your experience</legend>
          <FormField
            label="Years of experience (optional)"
            name="experience_years"
            type="number"
            min={0}
            max={60}
            value={form.experience_years}
            onChange={update}
            error={detail('experience_years')}
          />
        </fieldset>
      )}

      <button type="submit" className="button" disabled={submitting}>
        {submitting ? 'Saving…' : submitLabel}
      </button>
    </form>
  )
}
