import { useRef, useState, type ChangeEvent } from 'react'

import { parseApiError } from '../services/errors'
import {
  addPortfolioItem,
  deletePortfolioItem,
  removeCreatorPhoto,
  updatePortfolioCaption,
  uploadCreatorPhoto,
} from '../services/creators'
import type { CreatorProfile, PortfolioItem } from '../types/creator'
import { ImageTooBigError, prepareImages } from '../utils/prepareImage'
import { Avatar } from './Avatar'
import { Photo } from './Photo'

const MAX_PORTFOLIO = 12
const ACCEPT = 'image/jpeg,image/png,image/webp'

function useAction() {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      if (error instanceof ImageTooBigError) return setProblem(error.message)
      const parsed = parseApiError(error)
      setProblem(parsed.fieldErrors.image ?? parsed.message)
    } finally {
      setBusy(false)
    }
  }
  return { busy, problem, setProblem, run }
}

function Caption({ item, onSaved, disabled }: { item: PortfolioItem; onSaved: (item: PortfolioItem) => void; disabled: boolean }) {
  const [text, setText] = useState(item.caption)
  const save = async () => {
    if (text.trim() === item.caption) return
    onSaved(await updatePortfolioCaption(item.id, text))
  }
  return (
    <input
      aria-label="Caption"
      placeholder="Add a caption"
      value={text}
      maxLength={140}
      disabled={disabled}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => save().catch(() => setText(item.caption))}
    />
  )
}

interface Props {
  profile: CreatorProfile
  onChange: (profile: CreatorProfile) => void
}

/** Profile photo and portfolio of past work, shown on the public profile. */
export function CreatorMediaManager({ profile, onChange }: Props) {
  const photoInput = useRef<HTMLInputElement>(null)
  const portfolioInput = useRef<HTMLInputElement>(null)
  const photo = useAction()
  const portfolio = useAction()
  const locked = profile.approval_status === 'SUSPENDED'
  const remaining = MAX_PORTFOLIO - profile.portfolio.length

  const setPortfolio = (items: PortfolioItem[]) => onChange({ ...profile, portfolio: items })

  const onPhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    photo.run(async () => {
      const [ready] = await prepareImages([file])
      onChange(await uploadCreatorPhoto(ready))
    })
  }

  const onPortfolio = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (files.length === 0) return
    if (files.length > remaining) {
      return portfolio.setProblem(`You can add ${remaining} more photo${remaining === 1 ? '' : 's'} (maximum ${MAX_PORTFOLIO}).`)
    }
    portfolio.run(async () => {
      let items = profile.portfolio
      for (const file of await prepareImages(files)) {
        items = [...items, await addPortfolioItem(file, '')]
        setPortfolio(items)
      }
    })
  }

  return (
    <div className="media-manager">
      <section aria-labelledby="photo-heading">
        <h3 id="photo-heading">Profile photo</h3>
        <div className="photo-row">
          <Avatar name={profile.display_name} photo={profile.photo_thumbnail} size="large" />
          {!locked && (
            <div className="photo-actions">
              <input ref={photoInput} type="file" accept={ACCEPT} hidden onChange={onPhoto} aria-label="Choose a profile photo" />
              <button type="button" className="button button-secondary" disabled={photo.busy} onClick={() => photoInput.current?.click()}>
                {photo.busy ? 'Uploading…' : profile.photo ? 'Change photo' : 'Add a photo'}
              </button>
              {profile.photo && (
                <button
                  type="button"
                  className="button button-ghost"
                  disabled={photo.busy}
                  onClick={() => photo.run(async () => onChange(await removeCreatorPhoto()))}
                >
                  Remove
                </button>
              )}
              <p className="field-hint">A clear photo of you or your logo. It is cropped to a square.</p>
            </div>
          )}
        </div>
        {photo.problem && <p className="field-error" role="alert">{photo.problem}</p>}
      </section>

      <section aria-labelledby="portfolio-heading">
        <h3 id="portfolio-heading">Portfolio</h3>
        <p className="muted">Photos of your previous work. They appear on your public profile and help customers trust you.</p>
        {profile.portfolio.length > 0 && (
          <ul className="image-list">
            {profile.portfolio.map((item) => (
              <li key={item.id} className="image-item">
                <Photo
                  src={item.thumbnail}
                  alt={item.caption || 'Portfolio photo'}
                  fallback={<span className="image-missing">This photo was lost. Remove it and upload it again.</span>}
                />
                <Caption
                  item={item}
                  disabled={locked}
                  onSaved={(saved) => setPortfolio(profile.portfolio.map((p) => (p.id === saved.id ? saved : p)))}
                />
                {!locked && (
                  <button
                    type="button"
                    className="button button-small button-ghost"
                    disabled={portfolio.busy}
                    onClick={() =>
                      portfolio.run(async () => {
                        await deletePortfolioItem(item.id)
                        setPortfolio(profile.portfolio.filter((p) => p.id !== item.id))
                      })
                    }
                  >
                    Remove
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {!locked && (
          <>
            <input ref={portfolioInput} type="file" accept={ACCEPT} multiple hidden onChange={onPortfolio} aria-label="Add portfolio photos" />
            <button
              type="button"
              className="button button-secondary"
              disabled={portfolio.busy || remaining <= 0}
              onClick={() => portfolioInput.current?.click()}
            >
              {portfolio.busy ? 'Uploading…' : 'Add portfolio photos'}
            </button>
            <p className="field-hint">
              JPEG, PNG or WebP. Large photos are made smaller for you. {profile.portfolio.length} of {MAX_PORTFOLIO} added.
            </p>
          </>
        )}
        {portfolio.problem && <p className="field-error" role="alert">{portfolio.problem}</p>}
      </section>
    </div>
  )
}
