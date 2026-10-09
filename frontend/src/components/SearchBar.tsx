import { useState, type FormEvent } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'

/** Sends the customer to Explore with their search, keeping other filters when already there. */
export function SearchBar({ large = false }: { large?: boolean }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const current = params.get('q') ?? ''
  const [draft, setDraft] = useState({ text: current, from: current })

  // When the URL's search changes elsewhere (e.g. "Clear filters"), show that instead.
  const text = draft.from === current ? draft.text : current

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const next = new URLSearchParams(pathname === '/explore' ? params : undefined)
    const query = text.trim()
    if (query) next.set('q', query)
    else next.delete('q')
    next.delete('page')
    const search = next.toString()
    navigate(`/explore${search ? `?${search}` : ''}`)
  }

  return (
    <form className={`search-bar${large ? ' search-bar-large' : ''}`} role="search" onSubmit={handleSubmit}>
      <input
        type="search"
        name="q"
        value={text}
        onChange={(event) => setDraft({ text: event.target.value, from: current })}
        placeholder="Search products, services, creators…"
        aria-label="Search products, services and creators"
        maxLength={100}
      />
      <button type="submit" className="button">
        Search
      </button>
    </form>
  )
}
