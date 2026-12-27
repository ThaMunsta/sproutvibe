import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import DashboardPage from '../DashboardPage'

vi.mock('../../hooks/useAuth', () => ({ useAuth: () => ({ user: { name: 'Test User' } }) }))
vi.mock('../../api/notifications', () => ({ getVapidPublicKey: vi.fn(), subscribeUser: vi.fn() }))
vi.mock('../../api/plants', () => ({
  getPlants: vi.fn().mockResolvedValue([{ id: 1, name: 'Fern' }]),
  getHealthSummary: vi.fn().mockResolvedValue([]),
  updatePlant: vi.fn(),
}))
vi.mock('../../api/watering', () => ({
  getDueTasks: vi.fn(),
  markDone: vi.fn(),
  getScheduleSummary: vi.fn().mockResolvedValue([]),
  snoozeSchedule: vi.fn(),
}))

import { getPlants, updatePlant } from '../../api/plants'
import { getDueTasks, markDone, snoozeSchedule } from '../../api/watering'

const at = (days) => new Date(Date.now() + days * 86400000).toISOString()
const task = (over = {}) => ({
  id: 10, plant_id: 1, task_type: 'water', frequency_days: 7,
  next_due_at: at(-1), snoozed_until: null, ...over,
})

describe('DashboardPage due tasks', () => {
  beforeEach(() => vi.clearAllMocks())

  const renderWith = async (...tasks) => {
    getDueTasks.mockResolvedValue(tasks)
    render(<MemoryRouter><DashboardPage /></MemoryRouter>)
    await screen.findAllByRole('button', { name: 'Done' })
  }

  it('postpones a watering when the soil is still wet', async () => {
    snoozeSchedule.mockResolvedValue(task({ next_due_at: at(2), snoozed_until: at(2) }))
    await renderWith(task())
    await userEvent.click(screen.getByRole('button', { name: 'Still wet' }))
    expect(snoozeSchedule).toHaveBeenCalledWith(1, 10)
    expect(markDone).not.toHaveBeenCalled()
    expect(await screen.findByRole('status')).toHaveTextContent('check Fern again in 2 days')
    expect(screen.queryByRole('button', { name: 'Done' })).not.toBeInTheDocument()
  })

  it('only offers "still wet" for watering', async () => {
    await renderWith(task({ task_type: 'fertilize' }))
    expect(screen.queryByRole('button', { name: 'Still wet' })).not.toBeInTheDocument()
  })
})

describe('DashboardPage rooms', () => {
  let plants

  beforeEach(() => {
    vi.clearAllMocks()
    plants = [
      { id: 1, name: 'Fern', location: 'Kitchen' },
      { id: 2, name: 'Monty', location: 'Living room' },
      { id: 3, name: 'Basil', location: 'kitchen' },
      { id: 4, name: 'Ivy', location: null },
    ]
    getDueTasks.mockResolvedValue([])
    getPlants.mockImplementation(async () => plants.map(plant => ({ ...plant })))
    updatePlant.mockImplementation(async (id, change) => { Object.assign(plants.find(p => p.id === id), change) })
  })

  const open = async () => {
    render(<MemoryRouter><DashboardPage /></MemoryRouter>)
    await screen.findByText(/^My plants/)
  }
  // Every room heading, with the plants or tasks below it
  const layout = () => screen.queryAllByRole('heading', { level: 4 }).map(heading => [
    heading.textContent, ['Fern', 'Monty', 'Basil', 'Ivy'].filter(name => within(heading.closest('section')).queryByText(name)),
  ])

  it('groups the plants by room', async () => {
    await open()
    expect(layout()).toEqual([['Kitchen', ['Fern', 'Basil']], ['Living room', ['Monty']], ['No room yet', ['Ivy']]])
    expect(screen.getByRole('link', { name: /Monty/ })).toHaveAttribute('href', '/plants/2')
  })

  it('groups the due tasks by room too', async () => {
    getDueTasks.mockResolvedValue([task({ id: 1, plant_id: 4 }), task({ id: 2, plant_id: 2 }), task({ id: 3, plant_id: 3 })])
    await open()
    expect(layout().slice(0, 3)).toEqual([['Kitchen', ['Basil']], ['Living room', ['Monty']], ['No room yet', ['Ivy']]])
  })

  it('shows no headings while no plant has a room', async () => {
    plants.forEach(plant => { plant.location = null })
    getDueTasks.mockResolvedValue([task()])
    await open()
    expect(layout()).toEqual([])
    expect(screen.getByRole('link', { name: /Ivy/ })).toBeInTheDocument()
  })

  it('moves the plants you tap to a room', async () => {
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Set rooms' }))
    expect(screen.queryByRole('textbox', { name: 'Room' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Ivy' }))
    await userEvent.click(screen.getByRole('button', { name: 'Monty' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Room' }), ' Balcony ')
    await userEvent.click(screen.getByRole('button', { name: 'Move 2 plants' }))
    await waitFor(() => expect(layout()).toEqual([['Balcony', ['Monty', 'Ivy']], ['Kitchen', ['Fern', 'Basil']]]))
    expect(updatePlant.mock.calls).toEqual([[2, { location: 'Balcony' }], [4, { location: 'Balcony' }]])

    await userEvent.click(screen.getByRole('button', { name: 'Finish' }))
    expect(screen.getByRole('link', { name: /Ivy/ })).toBeInTheDocument()
  })

  it('joins a whole room with another', async () => {
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Set rooms' }))
    await userEvent.click(screen.getByRole('button', { name: 'Select all: Kitchen' }))
    expect(screen.getByRole('button', { name: 'Select none: Kitchen' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Living room' }))
    await userEvent.click(screen.getByRole('button', { name: 'Move 2 plants' }))
    await waitFor(() => expect(layout()).toEqual([['Living room', ['Fern', 'Monty', 'Basil']], ['No room yet', ['Ivy']]]))
  })

  it('shows what was moved and keeps the rest picked when it fails halfway', async () => {
    await open()
    await userEvent.click(screen.getByRole('button', { name: 'Set rooms' }))
    await userEvent.click(screen.getByRole('button', { name: 'Select all: Kitchen' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Room' }), 'Office')
    updatePlant.mockImplementationOnce(async () => { plants[0].location = 'Office' }).mockRejectedValueOnce(new Error('offline'))
    await userEvent.click(screen.getByRole('button', { name: 'Move 2 plants' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(layout()).toContainEqual(['Office', ['Fern']])
    expect(screen.getByRole('textbox', { name: 'Room' })).toHaveValue('Office')
    await userEvent.click(screen.getByRole('button', { name: 'Move 2 plants' }))
    await waitFor(() => expect(layout()).toContainEqual(['Office', ['Fern', 'Basil']]))
  })
})
