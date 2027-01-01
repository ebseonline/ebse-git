/** The API stores photos at up to 1600 px, so sending more only makes uploads slow or too big. */
const MAX_SIDE = 1600
const SMALL_ENOUGH = 1024 * 1024

/**
 * Shrinks a photo in the browser before it is uploaded: phone photos are often over the 5 MB
 * limit. Falls back to the original file whenever the browser can't do it; the API still
 * validates and re-encodes everything.
 */
export async function prepareImage(file: File): Promise<File> {
  if (file.size <= SMALL_ENOUGH || typeof createImageBitmap !== 'function') return file
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    const context = canvas.getContext('2d')
    if (!context) return file
    context.fillStyle = 'white' // JPEG has no transparency
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close()
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
    if (!blob || blob.size >= file.size) return file
    return new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' })
  } catch {
    return file
  }
}

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

/** Prepares every file; throws a readable message if one is still over the limit. */
export async function prepareImages(files: File[]): Promise<File[]> {
  const prepared: File[] = []
  for (const file of files) {
    const ready = await prepareImage(file) // one at a time: decoded photos use a lot of memory
    if (ready.size > MAX_UPLOAD_BYTES) throw new ImageTooBigError(file.name)
    prepared.push(ready)
  }
  return prepared
}

export class ImageTooBigError extends Error {
  constructor(name: string) {
    super(`“${name}” is larger than 5 MB.`)
  }
}
