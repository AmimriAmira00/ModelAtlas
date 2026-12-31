import { afterEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { clearToken, setToken } from '../api/client'
import { workflows } from '../api/workflows'
import WorkflowPage from '../pages/WorkflowPage'

afterEach(() => {vi.restoreAllMocks(); vi.unstubAllGlobals(); clearToken()})

it('builds and edits dependencies without making model calls', async () => {
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  vi.spyOn(workflows, 'list').mockResolvedValue({profiles:[],workflows:[],offerings:[]})
  const plan = vi.spyOn(workflows,'plan').mockRejectedValue(new Error('Cycle detected'))
  render(<WorkflowPage/>)
  const add = screen.getByRole('button',{name:'+ Add step'})
  fireEvent.click(add)
  fireEvent.click(add)
  fireEvent.click(screen.getByText('+ Dependency'))
  expect(screen.getByLabelText('From')).toHaveValue('n1')
  fireEvent.change(screen.getByLabelText('To'), {target:{value:'n1'}})
  fireEvent.click(screen.getByText('Recalculate'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Cycle detected')
  expect(plan.mock.calls[0][0].edges[0].target).toBe('n1')
  fireEvent.click(screen.getByText('Disconnect'))
  expect(screen.queryByLabelText('From')).toBeNull()
  fireEvent.click(screen.getByText('Remove'))
  expect(screen.getByLabelText('Edit step')).toHaveValue('n1')
})

it('sends bearer authentication and requests the exact version', async () => {
  setToken('workflow-test')
  const fetch = vi.fn(async (_url:string,_opts:RequestInit) => new Response('{}'))
  vi.stubGlobal('fetch',fetch)
  await workflows.open(12,3)
  expect(fetch.mock.calls[0][0]).toBe('/api/v1/workflows/12/versions/3')
  expect(fetch.mock.calls[0][1].headers).toMatchObject({Authorization:'Bearer workflow-test'})
})
