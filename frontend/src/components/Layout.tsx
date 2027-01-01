import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useState } from 'react'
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
  const { user, logout } = useAuth()
  const [q, setQ] = useState('')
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
              <button className="btn" type="button" onClick={() => void logout()}>Log out</button>
            </> : <NavLink to="/login" className="btn">Log in</NavLink>}
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  )
}
