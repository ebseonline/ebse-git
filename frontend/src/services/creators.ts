import type { CreatorProfile, CreatorProfileInput, PublicCreatorProfile } from '../types/creator'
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
