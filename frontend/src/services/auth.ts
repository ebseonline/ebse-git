import type {
  AccountUpdateInput,
  AuthResponse,
  RegisterInput,
  TokenPair,
  User,
} from '../types/auth'
import api, { authClient } from './api'

export async function register(input: RegisterInput): Promise<AuthResponse> {
  const { data } = await authClient.post<AuthResponse>('/auth/register/', input)
  return data
}

export async function login(identifier: string, password: string): Promise<AuthResponse> {
  const { data } = await authClient.post<AuthResponse>('/auth/token/', { identifier, password })
  return data
}

export async function logout(refresh: string): Promise<void> {
  await authClient.post('/auth/logout/', { refresh })
}

export async function getMe(): Promise<User> {
  const { data } = await api.get<User>('/users/me/')
  return data
}

export async function updateMe(input: AccountUpdateInput): Promise<User> {
  const { data } = await api.patch<User>('/users/me/', input)
  return data
}

export async function verifyEmail(token: string): Promise<void> {
  await authClient.post('/auth/email/verify/', { token })
}

export async function resendVerificationEmail(): Promise<void> {
  await api.post('/auth/email/resend/')
}

export async function requestPasswordReset(email: string): Promise<void> {
  await authClient.post('/auth/password/reset/', { email })
}

export async function confirmPasswordReset(uid: string, token: string, newPassword: string): Promise<void> {
  await authClient.post('/auth/password/reset/confirm/', { uid, token, new_password: newPassword })
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<TokenPair> {
  const { data } = await api.post<TokenPair>('/auth/password/change/', {
    current_password: currentPassword,
    new_password: newPassword,
  })
  return data
}
