import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { CreatorMediaManager } from '../components/CreatorMediaManager'
import { CreatorProfileForm } from '../components/CreatorProfileForm'
import { PageLoader } from '../components/PageLoader'
import { VerifiedBadge } from '../components/VerifiedBadge'
import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { parseApiError } from '../services/errors'
import { getMyCreatorProfile, submitForReview, updateMyCreatorProfile } from '../services/creators'
import type { CreatorProfile, CreatorProfileInput } from '../types/creator'

function StatusPanel({ profile }: { profile: CreatorProfile }) {
  switch (profile.approval_status) {
    case 'DRAFT':
      return (
        <Alert tone="info">
          <strong>Draft.</strong> Complete your profile below, then submit it for review.
        </Alert>
      )
    case 'PENDING_REVIEW':
      return (
        <Alert tone="info">
          <strong>Under review.</strong> The EBSE team is reviewing your profile. You can keep editing it meanwhile.
        </Alert>
      )
    case 'REJECTED':
      return (
        <Alert tone="warning">
          <strong>Changes needed.</strong> {profile.review_note || 'Please update your profile and submit it again.'}
        </Alert>
      )
    case 'APPROVED':
      return (
        <Alert tone="success">
          <strong>You're a Verified Creator.</strong> Your public profile is live.
        </Alert>
      )
    case 'SUSPENDED':
      return (
        <Alert tone="error">
          <strong>Suspended.</strong> {profile.review_note} Your profile is hidden and can't be edited. Contact EBSE
          support for help.
        </Alert>
      )
  }
}

function AvailabilityToggle({ profile, onChange }: { profile: CreatorProfile; onChange: (p: CreatorProfile) => void }) {
  const { submitting, error, run } = useSubmit()

  const toggle = async () => {
    const updated = await run(() => updateMyCreatorProfile({ is_accepting_orders: !profile.is_accepting_orders }))
    if (updated) onChange(updated)
  }

  return (
    <div className="card availability">
      <div>
        <h2>Availability</h2>
        <p className="muted">
          {profile.is_accepting_orders
            ? 'You are accepting new orders.'
            : 'You are not accepting new orders. Customers will see this on your profile.'}
        </p>
        {error && <p className="field-error">{error.message}</p>}
      </div>
      <label className="switch">
        <input
          type="checkbox"
          role="switch"
          checked={profile.is_accepting_orders}
          onChange={toggle}
          disabled={submitting}
          aria-label="Accepting orders"
        />
        <span>{profile.is_accepting_orders ? 'Accepting orders' : 'Paused'}</span>
      </label>
    </div>
  )
}

export function CreatorDashboardPage() {
  const { refreshUser } = useAuth()
  const [profile, setProfile] = useState<CreatorProfile | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const submit = useSubmit()
  const approvalNeeded = Boolean((useLocation().state as { approvalNeeded?: boolean } | null)?.approvalNeeded)

  useEffect(() => {
    getMyCreatorProfile()
      .then(setProfile)
      .catch((error) => setLoadError(parseApiError(error).message))
  }, [])

  if (loadError) return <Alert tone="error">{loadError}</Alert>
  if (!profile) return <PageLoader />

  const canEdit = profile.approval_status !== 'SUSPENDED'
  const canSubmit = profile.approval_status === 'DRAFT' || profile.approval_status === 'REJECTED'

  const handleSave = async (input: CreatorProfileInput) => {
    // A new save replaces any "missing for review" messages from an earlier submit attempt.
    submit.setError(null)
    const updated = await updateMyCreatorProfile(input)
    setProfile(updated)
    return updated
  }

  const handleSubmitForReview = async () => {
    const updated = await submit.run(() => submitForReview())
    if (updated) {
      setProfile(updated)
      await refreshUser()
    }
  }

  // Show "missing for review" errors next to the fields.
  const submitErrors = submit.error?.code === 'profile_incomplete' ? submit.error.fieldErrors : {}

  return (
    <section className="page">
      <div className="page-heading">
        <h1>
          {profile.display_name} {profile.is_verified && <VerifiedBadge />}
        </h1>
        {profile.is_verified && (
          <div className="heading-actions">
            <Link to="/creator/listings" className="button">
              My listings
            </Link>
            <Link to="/creator/orders" className="button">
              Orders received
            </Link>
            <Link to="/creator/requests" className="button button-accent">
              Customer requests
            </Link>
            <Link to={`/c/${profile.slug}`} className="button button-secondary">
              View public profile
            </Link>
          </div>
        )}
      </div>

      {approvalNeeded && profile.approval_status !== 'APPROVED' && (
        <Alert tone="warning">Only approved creators can add listings. Here is where your profile stands.</Alert>
      )}
      <StatusPanel profile={profile} />

      {profile.approval_status === 'APPROVED' && <AvailabilityToggle profile={profile} onChange={setProfile} />}

      {canSubmit && (
        <div className="card submit-card">
          <div>
            <h2>Ready for review?</h2>
            <p className="muted">Save your changes first, then submit. EBSE will review your profile.</p>
            {submit.error && submit.error.code !== 'profile_incomplete' && (
              <p className="field-error">{submit.error.message}</p>
            )}
            {submit.error?.code === 'profile_incomplete' && (
              <p className="field-error">{submit.error.message} Missing items are marked below.</p>
            )}
          </div>
          <button type="button" className="button" onClick={handleSubmitForReview} disabled={submit.submitting}>
            {submit.submitting ? 'Submitting…' : 'Submit for review'}
          </button>
        </div>
      )}

      <div className="card">
        <h2>Photo and portfolio</h2>
        <CreatorMediaManager profile={profile} onChange={setProfile} />
      </div>

      {canEdit && (
        <div className="card">
          <h2>Creator profile</h2>
          <CreatorProfileForm
            profile={profile}
            submitLabel="Save changes"
            onSave={handleSave}
            externalErrors={submitErrors}
          />
        </div>
      )}
    </section>
  )
}
