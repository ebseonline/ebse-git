import type { CreatorProfile, CreatorProfileInput, PortfolioItem, PublicCreatorProfile } from '../types/creator'
import api, { authClient } from './api'

export async function becomeCreator(input: CreatorProfileInput): Promise<CreatorProfile> {
  const { data } = await api.post<CreatorProfile>('/creators/me/', input)
  return data
}

export async function getMyCreatorProfile(): Promise<CreatorProfile> {
  const { data } = await api.get<CreatorProfile>('/creators/me/')
  return data
}

export async function updateMyCreatorProfile(input: CreatorProfileInput): Promise<CreatorProfile> {
  const { data } = await api.patch<CreatorProfile>('/creators/me/', input)
  return data
}

export async function submitForReview(): Promise<CreatorProfile> {
  const { data } = await api.post<CreatorProfile>('/creators/me/submit/')
  return data
}

export async function getPublicCreator(slug: string): Promise<PublicCreatorProfile> {
  const { data } = await authClient.get<PublicCreatorProfile>(`/creators/${encodeURIComponent(slug)}/`)
  return data
}

// Profile photo and portfolio ------------------------------------------------------------------

function imageForm(file: File, caption?: string) {
  const form = new FormData()
  form.append('image', file)
  if (caption !== undefined) form.append('caption', caption)
  return form
}

const MULTIPART = { headers: { 'Content-Type': undefined } }

export async function uploadCreatorPhoto(file: File): Promise<CreatorProfile> {
  const { data } = await api.post<CreatorProfile>('/creators/me/photo/', imageForm(file), MULTIPART)
  return data
}

export async function removeCreatorPhoto(): Promise<CreatorProfile> {
  const { data } = await api.delete<CreatorProfile>('/creators/me/photo/')
  return data
}

export async function addPortfolioItem(file: File, caption: string): Promise<PortfolioItem> {
  const { data } = await api.post<PortfolioItem>('/creators/me/portfolio/', imageForm(file, caption), MULTIPART)
  return data
}

export async function updatePortfolioCaption(id: string, caption: string): Promise<PortfolioItem> {
  const { data } = await api.patch<PortfolioItem>(`/creators/me/portfolio/${id}/`, { caption })
  return data
}

export async function deletePortfolioItem(id: string): Promise<void> {
  await api.delete(`/creators/me/portfolio/${id}/`)
}
