import { BrowserRouter, Route, Routes } from 'react-router-dom'

import { RequireAuth, RequireCreator, RequireVerifiedEmail } from './components/guards'
import { AuthProvider } from './context/AuthProvider'
import { MainLayout } from './layouts/MainLayout'
import { AccountPage } from './pages/AccountPage'
import { BecomeCreatorPage } from './pages/BecomeCreatorPage'
import { CreatorDashboardPage } from './pages/CreatorDashboardPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PublicCreatorPage } from './pages/PublicCreatorPage'
import { RegisterPage } from './pages/RegisterPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { VerifyEmailPage } from './pages/VerifyEmailPage'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route index element={<HomePage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="c/:slug" element={<PublicCreatorPage />} />
        <Route
          path="account"
          element={
            <RequireAuth>
              <AccountPage />
            </RequireAuth>
          }
        />
        <Route
          path="become-creator"
          element={
            <RequireAuth>
              <RequireVerifiedEmail action="become a creator">
                <BecomeCreatorPage />
              </RequireVerifiedEmail>
            </RequireAuth>
          }
        />
        <Route
          path="creator"
          element={
            <RequireAuth>
              <RequireCreator>
                <CreatorDashboardPage />
              </RequireCreator>
            </RequireAuth>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
