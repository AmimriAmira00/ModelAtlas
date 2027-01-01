import {fireEvent, render, screen, waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {afterEach, expect, it, vi} from 'vitest'
import {discovery} from '../api/discovery'
import {DiscoveryPage} from '../pages/DiscoveryPage'
import {ChangesPage} from '../pages/ChangesPage'

vi.mock('../auth/AuthContext',()=>({useAuth:()=>({user:null})}))
afterEach(()=>{vi.restoreAllMocks()})

it('preserves assistant context and zero budget without including private records',async()=>{
  const find = vi.spyOn(discovery,'search').mockResolvedValue({
    results:[], observations:[], answer:['Insufficient evidence.'], version:'offline',
    usage:{requests_per_month:1000,input_tokens_per_request:1,output_tokens_per_request:1},
    filters:{deployment:[],capabilities:[],free:false,budget:0}
  })
  render(<MemoryRouter><DiscoveryPage/></MemoryRouter>)
  fireEvent.click(screen.getByLabelText('Assistant'))
  fireEvent.change(screen.getByLabelText('Monthly budget'),{target:{value:'0'}})
  fireEvent.change(screen.getByLabelText('Discovery query'),{target:{value:'local'}})
  fireEvent.click(screen.getByText('Ask'))
  expect(await screen.findByText('Insufficient evidence.')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Discovery query'),{target:{value:'coding'}})
  fireEvent.click(screen.getByText('Ask'))
  await waitFor(()=>expect(find).toHaveBeenLastCalledWith(expect.objectContaining({previous:['local'],budget:'0',query:'coding'}),true))
})

it('requires an explicit opt-in and disables unavailable email',async()=>{
  vi.spyOn(discovery,'inbox').mockResolvedValue({alerts:[],in_app:false,email:false,email_available:false})
  const save=vi.spyOn(discovery,'preferences').mockResolvedValue({})
  render(<MemoryRouter><ChangesPage/></MemoryRouter>)
  const opt=await screen.findByLabelText('In app')
  expect(opt).not.toBeChecked()
  expect(screen.getByLabelText(/Email/)).toBeDisabled()
  fireEvent.click(opt)
  expect(save).toHaveBeenCalledWith(true,false)
})
