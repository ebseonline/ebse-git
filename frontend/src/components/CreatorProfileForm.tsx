import { useState, type ChangeEvent, type FormEvent } from 'react'

import { useSubmit } from '../hooks/useSubmit'
import type { CreatorProfile, CreatorProfileInput } from '../types/creator'
import { Alert } from './Alert'
import { FormField, TextAreaField } from './FormField'

const FULFILMENT_OPTIONS = [
  { name: 'offers_pickup', label: 'Pickup', hint: 'Customers collect from you' },
  { name: 'offers_creator_delivery', label: 'I deliver', hint: 'You deliver to the customer' },
  { name: 'offers_creator_travel', label: 'I travel', hint: 'You go to the customer (e.g. mehndi, photography)' },
  { name: 'offers_courier', label: 'Courier', hint: 'Shipped by courier' },
] as const

type FulfilmentName = (typeof FULFILMENT_OPTIONS)[number]['name']

interface FormState {
  display_name: string
  bio: string
  area: string
  city: string
  pincode: string
  latitude: string
  longitude: string
  service_radius_km: string
  offers_pickup: boolean
  offers_creator_delivery: boolean
  offers_creator_travel: boolean
  offers_courier: boolean
}

function toFormState(profile?: CreatorProfile): FormState {
  return {
    display_name: profile?.display_name ?? '',
    bio: profile?.bio ?? '',
    area: profile?.area ?? '',
    city: profile?.city ?? '',
    pincode: profile?.pincode ?? '',
    latitude: profile?.latitude?.toString() ?? '',
    longitude: profile?.longitude?.toString() ?? '',
    service_radius_km: profile?.service_radius_km?.toString() ?? '',
    offers_pickup: profile?.offers_pickup ?? false,
    offers_creator_delivery: profile?.offers_creator_delivery ?? false,
    offers_creator_travel: profile?.offers_creator_travel ?? false,
    offers_courier: profile?.offers_courier ?? false,
  }
}

function blankToNull(value: string): string | null {
  return value.trim() === '' ? null : value.trim()
}

function toInput(form: FormState): CreatorProfileInput {
  return {
    ...form,
    latitude: blankToNull(form.latitude),
    longitude: blankToNull(form.longitude),
    service_radius_km: blankToNull(form.service_radius_km),
  }
}

interface Props {
  profile?: CreatorProfile
  submitLabel: string
  onSave: (input: CreatorProfileInput) => Promise<CreatorProfile>
  /** Errors from outside the form, e.g. missing fields reported by "Submit for review". */
  externalErrors?: Record<string, string>
}

export function CreatorProfileForm({ profile, submitLabel, onSave, externalErrors = {} }: Props) {
  const [form, setForm] = useState<FormState>(() => toFormState(profile))
  const [saved, setSaved] = useState(false)
  const [locating, setLocating] = useState(false)
  const [locationError, setLocationError] = useState<string | null>(null)
  const { submitting, error, run } = useSubmit()

  const errors = { ...externalErrors, ...(error?.fieldErrors ?? {}) }

  const update = (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setSaved(false)
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  const toggle = (name: FulfilmentName) => {
    setSaved(false)
    setForm((current) => ({ ...current, [name]: !current[name] }))
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setLocationError('Your browser cannot share its location. Enter it manually instead.')
      return
    }
    setLocating(true)
    setLocationError(null)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false)
        setSaved(false)
        setForm((current) => ({
          ...current,
          latitude: position.coords.latitude.toFixed(3),
          longitude: position.coords.longitude.toFixed(3),
        }))
      },
      () => {
        setLocating(false)
        setLocationError('Could not get your location. Allow location access or enter it manually.')
      },
      { enableHighAccuracy: false, timeout: 10000 },
    )
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const result = await run(() => onSave(toInput(form)))
    if (result) setSaved(true)
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="creator-form">
      {saved && <Alert tone="success">Saved.</Alert>}
      {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}

      <fieldset>
        <legend>About you</legend>
        <FormField
          label="Name or brand"
          name="display_name"
          value={form.display_name}
          onChange={update}
          error={errors.display_name}
          maxLength={100}
          required
        />
        <TextAreaField
          label="Description"
          name="bio"
          value={form.bio}
          onChange={update}
          error={errors.bio}
          maxLength={2000}
          hint="What do you make or offer? What makes your work special?"
        />
      </fieldset>

      <fieldset>
        <legend>Where you work</legend>
        <div className="field-row">
          <FormField label="Area / locality" name="area" value={form.area} onChange={update} error={errors.area} />
          <FormField label="City" name="city" value={form.city} onChange={update} error={errors.city} />
          <FormField
            label="Pincode"
            name="pincode"
            inputMode="numeric"
            maxLength={6}
            value={form.pincode}
            onChange={update}
            error={errors.pincode}
          />
        </div>
        <p className="field-hint">
          Only your area and city are shown publicly. Your location is stored approximately (about 100 m) and
          is used for distance only, never shown. No street address is needed.
        </p>
        <div className="location-row">
          <button type="button" className="button button-secondary" onClick={useMyLocation} disabled={locating}>
            {locating ? 'Finding you…' : 'Use my current location'}
          </button>
          <FormField label="Latitude" name="latitude" inputMode="decimal" value={form.latitude} onChange={update} error={errors.latitude} />
          <FormField label="Longitude" name="longitude" inputMode="decimal" value={form.longitude} onChange={update} error={errors.longitude} />
        </div>
        {locationError && <p className="field-error">{locationError}</p>}
        <FormField
          label="Service radius (km)"
          name="service_radius_km"
          type="number"
          min={1}
          max={100}
          value={form.service_radius_km}
          onChange={update}
          error={errors.service_radius_km}
          hint="How far from your location you serve customers (1–100 km)."
        />
      </fieldset>

      <fieldset>
        <legend>How customers get your work</legend>
        <div className="checkbox-grid">
          {FULFILMENT_OPTIONS.map((option) => (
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
      </fieldset>

      <button type="submit" className="button" disabled={submitting}>
        {submitting ? 'Saving…' : submitLabel}
      </button>
    </form>
  )
}
