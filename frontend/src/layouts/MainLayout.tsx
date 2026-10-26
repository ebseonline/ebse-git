import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import logo from '../assets/brand/ebse-logo.png'

import { EmailVerificationBanner } from '../components/EmailVerificationBanner'
import { LocationPicker } from '../components/LocationPicker'
import { SearchBar } from '../components/SearchBar'
import { useAuth } from '../hooks/useAuth'

function Logo() {
  return (
    <Link to="/" className="logo" aria-label="EBSE home">
      <img src={logo} alt="" className="logo-image" width={35} height={44} />
      <span className="logo-text">EBSE</span>
    </Link>
  )
}

function AccountLinks() {
  const { user, status, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => {
    await logout()
    navigate('/')
  }

  if (status === 'loading') return null
  if (!user) {
    return (
      <>
        <NavLink to="/login" className="nav-link">
          Login
        </NavLink>
        <Link to="/register" className="button button-secondary">
          Sign Up
        </Link>
      </>
    )
  }
  return (
    <>
      <NavLink to="/account" className="nav-link">
        {user.first_name || user.username}
      </NavLink>
      <button type="button" className="button button-ghost" onClick={handleLogout}>
        Log out
      </button>
    </>
  )
}

function Header() {
  const { user, status } = useAuth()
  const onHome = useLocation().pathname === '/'

  return (
    <header className="site-header">
      <div className="container header-top">
        <Logo />
        {/* The home page has its own, larger search box in the hero. */}
        <div className="header-search">{!onHome && <SearchBar />}</div>
        <LocationPicker />
        <div className="header-account">
          <AccountLinks />
        </div>
      </div>
      <div className="header-nav-row">
        <nav className="container header-nav" aria-label="Main">
          <NavLink to="/explore" className="nav-link">
            Explore
          </NavLink>
          <NavLink to="/categories" className="nav-link">
            Categories
          </NavLink>
          {/* Notifications are added when messaging and orders exist. */}
          <span className="header-nav-spacer" />
          {status !== 'loading' && user?.is_creator && (
            <NavLink to="/creator" className="nav-link">
              Creator Dashboard
            </NavLink>
          )}
          <Link to="/offer" className="button button-small button-accent">
            Sell or offer a service
          </Link>
        </nav>
      </div>
    </header>
  )
}

function Footer() {
  return (
    <footer className="site-footer">
      <div className="container footer-inner">
        <div>
          <strong>EBSE</strong> · Everyone Buys. Everyone Sells.
          <p className="footer-note">Turning Skills into Opportunities.</p>
        </div>
        <nav aria-label="Footer" className="footer-nav">
          <Link to="/explore">Explore</Link>
          <Link to="/categories">Categories</Link>
          <Link to="/offer">Sell or offer a service</Link>
          <Link to="/needs">I Need…</Link>
        </nav>
        <p className="footer-note">© {new Date().getFullYear()} EBSE</p>
      </div>
    </footer>
  )
}

export function MainLayout() {
  return (
    <div className="app-shell">
      <Header />
      <EmailVerificationBanner />
      <main className="site-main">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
