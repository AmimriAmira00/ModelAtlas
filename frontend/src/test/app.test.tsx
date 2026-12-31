import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import { AuthProvider } from '../auth/AuthContext'

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<any>('../api/client')
  return {
    ...actual,
    getToken: () => null,
    api: {
      ...actual.api,
      me: vi.fn(),
      categories: vi.fn().mockResolvedValue({ items: [{ id: 1, slug: 'llm', name: 'Large Language Models' }], total: 1, page: 1, page_size: 50, pages: 1 }),
      providers: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 6, pages: 0 }),
      models: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 6, pages: 0 }),
      offerings: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 6, pages: 0 }),
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
    },
  }
})

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>
  )
}

describe('App routing', () => {
  it('renders discovery dashboard and navigation', async () => {
    renderApp('/')
    expect(await screen.findByText('Discovery dashboard')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Providers' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Models' })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Log in' }).length).toBeGreaterThan(0)
  })

  it('renders login page', async () => {
    renderApp('/login')
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toBeInTheDocument()
  })

  it('renders registration page', async () => {
    renderApp('/register')
    expect(await screen.findByRole('heading', { name: 'Create account' })).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
  })

  it('redirects protected workspace to login', async () => {
    renderApp('/workspace')
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  })
})
