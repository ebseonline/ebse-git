import { useState } from 'react'

import type { ListingImage } from '../types/catalog'
import { Photo } from './Photo'

export function ImageGallery({ images, title }: { images: ListingImage[]; title: string }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)

  if (images.length === 0) {
    return (
      <div className="gallery-main gallery-empty" aria-hidden="true">
        {title.charAt(0).toUpperCase()}
      </div>
    )
  }

  const selected = images.find((image) => image.id === selectedId) ?? images[0]

  return (
    <div className="gallery">
      <div className="gallery-main">
        <Photo src={selected.image} alt={title} fallback={<span className="muted">This photo isn’t available.</span>} />
      </div>
      {images.length > 1 && (
        <div className="gallery-thumbs">
          {images.map((image, index) => (
            <button
              type="button"
              key={image.id}
              className={`gallery-thumb${image.id === selected.id ? ' is-active' : ''}`}
              aria-label={`Photo ${index + 1} of ${images.length}`}
              aria-pressed={image.id === selected.id}
              onClick={() => setSelectedId(image.id)}
            >
              <img src={image.thumbnail} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
