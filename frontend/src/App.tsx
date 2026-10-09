import { BrowserRouter, Route, Routes } from 'react-router-dom'

import type { ReactNode } from 'react'

import { RequireApprovedCreator, RequireAuth, RequireCreator, RequireVerifiedEmail } from './components/guards'
import { AuthProvider } from './context/AuthProvider'
import { PlaceProvider } from './context/PlaceProvider'
import { MainLayout } from './layouts/MainLayout'
import { AccountPage } from './pages/AccountPage'
import { BecomeCreatorPage } from './pages/BecomeCreatorPage'
import { CategoriesPage } from './pages/CategoriesPage'
import { CreatorDashboardPage } from './pages/CreatorDashboardPage'
import { ExplorePage } from './pages/ExplorePage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { ListingDetailPage } from './pages/ListingDetailPage'
import { EditListingPage, NewListingPage } from './pages/ListingEditorPage'
import { LoginPage } from './pages/LoginPage'
import { MyListingsPage } from './pages/MyListingsPage'
import { NeedsPage } from './pages/NeedsPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { OfferPage } from './pages/OfferPage'
import { PublicCreatorPage } from './pages/PublicCreatorPage'
import { RegisterPage } from './pages/RegisterPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { VerifyEmailPage } from './pages/VerifyEmailPage'

/** Listing management: logged in, verified email, approved creator. The API enforces the same. */
function ApprovedCreatorOnly({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <RequireVerifiedEmail action="offer products or services">
        <RequireApprovedCreator>{children}</RequireApprovedCreator>
      </RequireVerifiedEmail>
    </RequireAuth>
  )
}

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
        <Route path="explore" element={<ExplorePage />} />
        <Route path="categories" element={<CategoriesPage />} />
        <Route path="l/:slug" element={<ListingDetailPage />} />
        <Route path="offer" element={<OfferPage />} />
        <Route path="needs" element={<NeedsPage />} />
        <Route path="creator/listings" element={<ApprovedCreatorOnly><MyListingsPage /></ApprovedCreatorOnly>} />
        <Route path="creator/listings/new/:type" element={<ApprovedCreatorOnly><NewListingPage /></ApprovedCreatorOnly>} />
        <Route path="creator/listings/:id/edit" element={<ApprovedCreatorOnly><EditListingPage /></ApprovedCreatorOnly>} />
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
        <PlaceProvider>
          <AppRoutes />
        </PlaceProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
