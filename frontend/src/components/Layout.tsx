import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Suspense, useState } from 'react'
import { Loading } from './State'
import { useAuth } from '../auth/AuthContext'

const nav = [
  { to: '/', label: 'Discovery' },
  { to: '/discover', label: 'Knowledge search' },
  { to: '/providers', label: 'Providers' },
  { to: '/models', label: 'Models' },
  { to: '/community', label: 'Community' },
]
const authNav = [
  { to: '/projects', label: 'Projects' },
  { to: '/workflows', label: 'Workflow architect' },
  { to: '/benchmarks', label: 'Benchmarks' },
  { to: '/workspace', label: 'Workspace' },
  { to: '/collections', label: 'Collections' },
  { to: '/bookmarks', label: 'Bookmarks' },
  { to: '/notes', label: 'Notes' },
  { to: '/settings', label: 'Account settings' },
  { to: '/alerts', label: 'Catalog alerts' },
]

export function Layout() {
  const { user, logout, loading } = useAuth()
  const [q, setQ] = useState('')
  const [logoutWarning, setLogoutWarning] = useState(false)
  const [theme, setTheme] = useState<'light' | 'dark'>(() => (localStorage.getItem('theme') as 'dark' | 'light') || 'light')
  const navigate = useNavigate()

  function toggleTheme() {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next); localStorage.setItem('theme', next); document.documentElement.dataset.theme = next
  }
  // apply on mount
  if (typeof document !== 'undefined') document.documentElement.dataset.theme = theme

  function onSearch(e: React.FormEvent) {
    e.preventDefault()
    const term = q.trim()
    navigate(term ? `/models?q=${encodeURIComponent(term)}` : '/models')
  }

  return (
    <div className="app">
      <a className="skip" href="#content">Skip to content</a>
      <aside className="sidebar">
        <div className="brand">ModelAtlas</div>
        <div className="brand-sub">AI model discovery for builders</div>
        <nav className="nav" aria-label="Main navigation">
          {nav.map(i => <NavLink key={i.to} to={i.to} end={i.to === '/'} className={({isActive}) => isActive ? 'active' : ''}>{i.label}</NavLink>)}
          {user && authNav.map(i => <NavLink key={i.to} to={i.to}>{i.label}</NavLink>)}
          {!user && <>
            <NavLink to="/login">Log in</NavLink>
            <NavLink to="/register">Register</NavLink>
          </>}
        </nav>
      </aside>
      <div className="main">
        <header className="topbar">
          <form className="search" onSubmit={onSearch} role="search">
            <label className="sr-only" htmlFor="global-search" style={{position:'absolute',left:-9999}}>Search models</label>
            <input id="global-search" placeholder="Search models, providers, capabilities…" value={q} onChange={e => setQ(e.target.value)} />
            <button className="btn" type="submit">Search</button>
          </form>
          <div className="row">
            <button className="btn" type="button" onClick={toggleTheme} aria-label="Toggle theme">{theme === 'light' ? 'Dark mode' : 'Light mode'}</button>
            {user ? <>
              <span className="muted small">{user.display_name || user.email}</span>
              <button className="btn" type="button" title="Sign out on all devices" onClick={async () => {
                setQ('')
                setLogoutWarning(!(await logout()))
              }}>Log out</button>
            </> : <NavLink to="/login" className="btn">Log in</NavLink>}
          </div>
        </header>
        <main id="content" tabIndex={-1} className="content">
          {logoutWarning && !user && <p role="alert">Signed out of this tab. Other sessions may still be active. Sign in and log out again when connected.</p>}
          <Suspense fallback={<Loading/>}>{loading ? <Loading/> : <Outlet key={user?.id??'guest'}/>}</Suspense>
          <footer className="row small">
            <a href="/docs" target="_blank" rel="noreferrer">API documentation</a>
            <details><summary>Give feedback</summary>
              <p>Report catalog issues in Community → Catalog correction. For usability feedback, copy a template to send to your operator. Remove private data.</p>
              <textarea aria-label="Feedback template" defaultValue={'Page:\nExpected result:\nWhat happened:\nRequest ID (optional):'}/>
              <button className="btn" onClick={async e=>{
                const b=e.currentTarget
                try {await navigator.clipboard.writeText(b.parentElement!.querySelector('textarea')!.value); b.textContent='Copied'}
                catch {b.textContent='Select the text and copy manually'}
              }}>Copy feedback</button>
            </details>
          </footer>
        </main>
      </div>
    </div>
  )
}
