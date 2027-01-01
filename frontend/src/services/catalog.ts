import type {
  Category,
  CreatorCard,
  CreatorQuery,
  ListingCard,
  ListingDetail,
  ListingImage,
  ListingInput,
  ListingQuery,
  ListingType,
  MyListing,
  Page,
  Subcategory,
} from '../types/catalog'
import api, { authClient } from './api'

/** Drops empty values so the URL and the API only see filters that are set. */
function cleanParams(params: object): Record<string, string | number | boolean> {
  const cleaned: Record<string, string | number | boolean> = {}
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '' && value !== false) cleaned[key] = value
  }
  return cleaned
}

// Public marketplace (no login needed) -------------------------------------------------------

export async function getCategories(): Promise<Category[]> {
  const { data } = await authClient.get<Category[]>('/categories/')
  return data
}

export async function getListings(query: ListingQuery = {}): Promise<Page<ListingCard>> {
  const { data } = await authClient.get<Page<ListingCard>>('/listings/', { params: cleanParams(query) })
  return data
}

export async function getListing(slug: string, point?: { lat: number; lng: number }): Promise<ListingDetail> {
  const { data } = await authClient.get<ListingDetail>(`/listings/${encodeURIComponent(slug)}/`, {
    params: point,
  })
  return data
}

export async function getListingCities(): Promise<string[]> {
  const { data } = await authClient.get<string[]>('/listings/cities/')
  return data
}

export async function getCreators(query: CreatorQuery = {}): Promise<Page<CreatorCard>> {
  const { data } = await authClient.get<Page<CreatorCard>>('/creators/', { params: cleanParams(query) })
  return data
}

// A creator's own listings (approved creators) -----------------------------------------------

const MINE = '/creators/me/listings/'

/** Adds a category that isn't in the list; returns the existing one if the name is taken. */
export async function addCategory(name: string, type: ListingType): Promise<Subcategory> {
  const { data } = await api.post<Subcategory>('/creators/me/categories/', { name, listing_type: type })
  return data
}

export async function getMyListings(): Promise<MyListing[]> {
  const { data } = await api.get<MyListing[]>(MINE)
  return data
}

export async function getMyListing(id: string): Promise<MyListing> {
  const { data } = await api.get<MyListing>(`${MINE}${id}/`)
  return data
}

export async function createListing(input: ListingInput): Promise<MyListing> {
  const { data } = await api.post<MyListing>(MINE, input)
  return data
}

export async function updateListing(id: string, input: ListingInput): Promise<MyListing> {
  const { data } = await api.patch<MyListing>(`${MINE}${id}/`, input)
  return data
}

export async function archiveListing(id: string): Promise<void> {
  await api.delete(`${MINE}${id}/`)
}

export async function publishListing(id: string): Promise<MyListing> {
  const { data } = await api.post<MyListing>(`${MINE}${id}/publish/`)
  return data
}

export async function pauseListing(id: string): Promise<MyListing> {
  const { data } = await api.post<MyListing>(`${MINE}${id}/pause/`)
  return data
}

export async function uploadListingImage(id: string, file: File): Promise<ListingImage> {
  const form = new FormData()
  form.append('image', file)
  // Let the browser set the multipart boundary.
  const { data } = await api.post<ListingImage>(`${MINE}${id}/images/`, form, {
    headers: { 'Content-Type': undefined },
  })
  return data
}

export async function deleteListingImage(id: string, imageId: string): Promise<void> {
  await api.delete(`${MINE}${id}/images/${imageId}/`)
}

export async function reorderListingImages(id: string, order: string[]): Promise<MyListing> {
  const { data } = await api.post<MyListing>(`${MINE}${id}/images/reorder/`, { order })
  return data
}
