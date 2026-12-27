import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import AwayPage from '../AwayPage'

vi.mock('../../api/away', () => ({ getAwayPlan: vi.fn() }))
import { getAwayPlan } from '../../api/away'

const plant = (id, name, over = {}) => ({ id, name, species: null, photo_url: null, location: null, how: null, ...over })
const plan = {
  plants: [plant(1, 'Fern', { location: 'Kitchen', how: 'A cup of water' }), plant(2, 'Monty', { location: 'Office' }), plant(3, 'Ivy')],
  before: [2],
  visits: [{ day: '2099-01-06', plant_ids: [1] }],
  no_schedule: [3],
}
const TRIP = '/away?leave=2099-01-03&back=2099-01-10'

const open = (url = TRIP) => render(<MemoryRouter initialEntries={[url]}><AwayPage /></MemoryRouter>)

describe('AwayPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
    getAwayPlan.mockResolvedValue(plan)
    vi.stubGlobal('print', vi.fn())
  })
  afterEach(() => {
    delete navigator.share
    vi.unstubAllGlobals()
  })

  it('asks for the dates and then shows the list', async () => {
    open('/away')
    expect(getAwayPlan).not.toHaveBeenCalled()
    fireEvent.change(screen.getByLabelText('Day you leave'), { target: { value: '2099-01-03' } })
    fireEvent.change(screen.getByLabelText("Day you're back"), { target: { value: '2099-01-10' } })
    const sheet = await screen.findByRole('article')
    expect(getAwayPlan.mock.calls).toEqual([['2099-01-03', '2099-01-10']])
    expect(within(sheet).getByRole('heading', { level: 2 })).toHaveTextContent('Plant care, 3 January to 10 January 2099')
    expect(within(sheet).getByRole('heading', { name: 'Tuesday 6 January' })).toBeInTheDocument()
    expect(within(sheet).getByText('A cup of water')).toBeInTheDocument()
    // That is for you, not for the sitter
    expect(within(sheet).queryByText(/Monty/)).toBeNull()
    expect(within(sheet).getByText(/Except maybe Ivy/)).toBeInTheDocument()
    expect(screen.getByText('Water these on Saturday 3 January:')).toBeInTheDocument()
    expect(screen.getByText('Monty')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ivy' })).toHaveAttribute('href', '/plants/3')
  })

  it.each([
    ['/away?leave=2099-01-10&back=2099-01-03', /has to be after the day you leave/],
    ['/away?leave=0002-01-10&back=2099-01-03', /already passed/], // while you type the year
  ])('does not accept a trip that cannot be: %s', (url, problem) => {
    open(url)
    expect(screen.getByText(problem)).toBeInTheDocument()
    expect(getAwayPlan).not.toHaveBeenCalled()
  })

  it('says so if nobody has to come', async () => {
    getAwayPlan.mockResolvedValue({ ...plan, visits: [], no_schedule: [] })
    open()
    expect(await screen.findByText(/Your plants need no water until you're back/)).toBeInTheDocument()
    expect(screen.queryByRole('article')).toBeNull()
  })

  it('puts your note on the list, and keeps it', async () => {
    const { unmount } = open()
    await userEvent.type(await screen.findByLabelText('Note for your plant sitter'), 'Key is with Sam')
    expect(within(screen.getByRole('article')).getByText('Key is with Sam')).toBeInTheDocument()
    unmount()
    open()
    expect(await screen.findByLabelText('Note for your plant sitter')).toHaveValue('Key is with Sam')
  })

  it('prints, with the trip as the name of the PDF', async () => {
    document.title = 'SproutVibe'
    const { unmount } = open()
    await userEvent.click(await screen.findByRole('button', { name: 'Print or save as PDF' }))
    expect(window.print).toHaveBeenCalled()
    expect(document.title).toBe('Plant care, 3 January to 10 January 2099')
    unmount()
    expect(document.title).toBe('SproutVibe')
  })

  it('sends it as a message where that is possible', async () => {
    navigator.share = vi.fn().mockRejectedValueOnce(new DOMException('closed', 'AbortError')).mockRejectedValue(new Error('broken'))
    open()
    const send = await screen.findByRole('button', { name: 'Send as a message' })
    await userEvent.click(send)
    expect(navigator.share).toHaveBeenCalledWith({
      title: 'Plant care, 3 January to 10 January 2099', text: expect.stringContaining('Tuesday 6 January\nKitchen: Fern'),
    })
    expect(screen.queryByRole('alert')).toBeNull()
    await userEvent.click(send)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('copies it everywhere else', async () => {
    const user = userEvent.setup() // comes with a clipboard
    open()
    await user.click(await screen.findByRole('button', { name: 'Copy as text' }))
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
    expect(await navigator.clipboard.readText()).toContain('- Fern: A cup of water')
  })

  it('can try again when it fails', async () => {
    getAwayPlan.mockRejectedValueOnce(new Error('offline'))
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('article')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })
})
