import { useRef, useState, type ChangeEvent } from 'react'

import { parseApiError } from '../services/errors'
import { deleteListingImage, getMyListing, reorderListingImages, uploadListingImage } from '../services/catalog'
import type { MyListing } from '../types/catalog'
import { ImageTooBigError, prepareImages } from '../utils/prepareImage'
import { Photo } from './Photo'

const MAX_IMAGES = 6
const ACCEPT = 'image/jpeg,image/png,image/webp'

interface Props {
  listing: MyListing
  onChange: (listing: MyListing) => void
  disabled?: boolean
}

/** Photos are uploaded straight to the API, which validates, resizes and strips their metadata. */
export function ImageUploader({ listing, onChange, disabled = false }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const images = listing.images
  const remaining = MAX_IMAGES - images.length

  const run = async (label: string, action: () => Promise<MyListing>) => {
    setBusy(label)
    setProblem(null)
    try {
      onChange(await action())
    } catch (error) {
      if (error instanceof ImageTooBigError) return setProblem(error.message)
      const parsed = parseApiError(error)
      setProblem(parsed.fieldErrors.image ?? parsed.message)
      // Some uploads may have succeeded before the failure; show what is really stored.
      getMyListing(listing.id).then(onChange).catch(() => {})
    } finally {
      setBusy(null)
    }
  }

  const handleFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (files.length === 0) return
    if (files.length > remaining) {
      setProblem(`You can add ${remaining} more photo${remaining === 1 ? '' : 's'} (maximum ${MAX_IMAGES}).`)
      return
    }
    run('Uploading…', async () => {
      for (const file of await prepareImages(files)) {
        await uploadListingImage(listing.id, file)
      }
      return getMyListing(listing.id)
    })
  }

  const makeCover = (imageId: string) =>
    run('Saving…', () =>
      reorderListingImages(listing.id, [imageId, ...images.filter((i) => i.id !== imageId).map((i) => i.id)]),
    )

  const remove = (imageId: string) =>
    run('Removing…', async () => {
      await deleteListingImage(listing.id, imageId)
      return getMyListing(listing.id)
    })

  return (
    <div className="image-uploader">
      {images.length > 0 && (
        <ul className="image-list">
          {images.map((image, index) => (
            <li key={image.id} className="image-item">
              <Photo
                src={image.thumbnail}
                alt={`Photo ${index + 1}`}
                fallback={<span className="image-missing">This photo was lost. Remove it and upload it again.</span>}
              />
              {index === 0 && <span className="chip chip-overlay">Cover</span>}
              {!disabled && (
                <div className="image-actions">
                  {index > 0 && (
                    <button type="button" className="button button-small button-secondary" onClick={() => makeCover(image.id)} disabled={busy !== null}>
                      Make cover
                    </button>
                  )}
                  <button type="button" className="button button-small button-ghost" onClick={() => remove(image.id)} disabled={busy !== null}>
                    Remove
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {!disabled && (
        <>
          <input ref={input} type="file" accept={ACCEPT} multiple hidden onChange={handleFiles} aria-label="Add photos" />
          <button
            type="button"
            className="button button-secondary"
            onClick={() => input.current?.click()}
            disabled={busy !== null || remaining <= 0}
          >
            {busy ?? (images.length === 0 ? 'Add photos' : 'Add more photos')}
          </button>
          <p className="field-hint">
            JPEG, PNG or WebP. Large photos are made smaller for you. {images.length} of {MAX_IMAGES} added. The first photo is the cover.
          </p>
        </>
      )}
      {problem && (
        <p className="field-error" role="alert">
          {problem}
        </p>
      )}
    </div>
  )
}
