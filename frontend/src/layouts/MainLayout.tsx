import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'

import { EmailVerificationBanner } from '../components/EmailVerificationBanner'
import { useAuth } from '../hooks/useAuth'

function Logo() {
  return (
    <Link to="/" className="logo" aria-label="EBSE home">
      <span className="logo-mark" aria-hidden="true">
        E
      </span>
      <span className="logo-text">EBSE</span>
    </Link>
  )
}

function Header() {
  const { user, status, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => {
    await logout()
    navigate('/')
  }

  return (
    <header className="site-header">
      <div className="container header-inner">
        <Logo />
        {/* Categories / Explore are added when those features exist. */}
        <nav className="header-nav" aria-label="Main">
          {status !== 'loading' &&
            (user?.is_creator ? (
              <NavLink to="/creator" className="nav-link">
                Creator Dashboard
              </NavLink>
            ) : (
              <NavLink to="/become-creator" className="nav-link">
                Become a Creator
              </NavLink>
            ))}
          {status === 'authenticated' && user ? (
            <>
              <NavLink to="/account" className="nav-link">
                {user.first_name || user.username}
              </NavLink>
              <button type="button" className="button button-ghost" onClick={handleLogout}>
                Log out
              </button>
            </>
          ) : status === 'anonymous' ? (
            <>
              <NavLink to="/login" className="nav-link">
                Login
              </NavLink>
              <Link to="/register" className="button">
                Sign Up
              </Link>
            </>
          ) : null}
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
          <Link to="/become-creator">Become a Creator</Link>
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
