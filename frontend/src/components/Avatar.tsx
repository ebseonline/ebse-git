import { Photo } from './Photo'

interface Props {
  name: string
  photo?: string | null
  size?: 'small' | 'medium' | 'large'
}

/** A creator's photo, or the first letter of their name. */
export function Avatar({ name, photo, size = 'medium' }: Props) {
  return (
    <span className={`avatar avatar-${size}`} aria-hidden="true">
      <Photo src={photo} fallback={name.charAt(0).toUpperCase()} />
    </span>
  )
}
