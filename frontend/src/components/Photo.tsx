import { useState, type ImgHTMLAttributes, type ReactNode } from 'react'

interface Props extends Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'> {
  src: string | null | undefined
  /** Shown when there is no photo or it can't be loaded, instead of a broken-image icon. */
  fallback: ReactNode
}

export function Photo({ src, fallback, alt = '', ...props }: Props) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  if (!src || failedSrc === src) return <>{fallback}</>
  return <img src={src} alt={alt} onError={() => setFailedSrc(src)} {...props} />
}
