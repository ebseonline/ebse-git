import { Navigate, useNavigate } from 'react-router-dom'

import { CreatorProfileForm } from '../components/CreatorProfileForm'
import { useAuth } from '../hooks/useAuth'
import { becomeCreator } from '../services/creators'
import type { CreatorProfileInput } from '../types/creator'

export function BecomeCreatorPage() {
  const { user, refreshUser } = useAuth()
  const navigate = useNavigate()

  if (user?.is_creator) return <Navigate to="/creator" replace />

  const handleSave = async (input: CreatorProfileInput) => {
    const profile = await becomeCreator(input)
    await refreshUser()
    navigate('/creator', { replace: true })
    return profile
  }

  return (
    <section className="page narrow-page">
      <h1>Become a Creator</h1>
      <p className="lead">
        Sell your products and services on EBSE with the same account you shop with. You stay a customer too.
      </p>
      <ol className="mini-steps">
        <li>Fill in your creator profile. You can save it as a draft.</li>
        <li>Submit it for review.</li>
        <li>Once EBSE approves it, you get the Verified Creator badge and can start listing.</li>
      </ol>
      <CreatorProfileForm submitLabel="Save draft" onSave={handleSave} />
    </section>
  )
}
