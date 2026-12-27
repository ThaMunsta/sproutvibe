import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import DashboardPage from '../DashboardPage'

vi.mock('../../hooks/useAuth', () => ({ useAuth: () => ({ user: { name: 'Test User' } }) }))
vi.mock('../../api/notifications', () => ({ getVapidPublicKey: vi.fn(), subscribeUser: vi.fn() }))
vi.mock('../../api/plants', () => ({
  getPlants: vi.fn().mockResolvedValue([{ id: 1, name: 'Fern' }]),
  getHealthSummary: vi.fn().mockResolvedValue([]),
}))
vi.mock('../../api/watering', () => ({
  getDueTasks: vi.fn(),
  markDone: vi.fn(),
  getScheduleSummary: vi.fn().mockResolvedValue([]),
  snoozeSchedule: vi.fn(),
  updateSchedule: vi.fn(),
}))

import { getDueTasks, markDone, snoozeSchedule, updateSchedule } from '../../api/watering'

// Same shape as the API: UTC, no timezone suffix
const utc = (days) => new Date(Date.now() + days * 86400000).toISOString().replace('Z', '')
const task = (over = {}) => ({
  id: 10, plant_id: 1, task_type: 'water', frequency_days: 7,
  next_due_at: utc(-1), snoozed_until: null, notes: null, ...over,
})

describe('DashboardPage due tasks', () => {
  beforeEach(() => vi.clearAllMocks())

  const renderWith = async (...tasks) => {
    getDueTasks.mockResolvedValue(tasks)
    render(<MemoryRouter><DashboardPage /></MemoryRouter>)
    await screen.findAllByRole('button', { name: 'Done' })
  }

  it('shows the saved instructions', async () => {
    await renderWith(task({ notes: 'Top 3 cm should be dry' }))
    expect(screen.getByText('Top 3 cm should be dry')).toBeInTheDocument()
  })

  it('postpones a watering when the soil is still wet', async () => {
    snoozeSchedule.mockResolvedValue(task({ next_due_at: utc(2), snoozed_until: utc(2) }))
    await renderWith(task())
    await userEvent.click(screen.getByRole('button', { name: 'Still wet' }))
    expect(snoozeSchedule).toHaveBeenCalledWith(1, 10)
    expect(markDone).not.toHaveBeenCalled()
    expect(await screen.findByRole('status')).toHaveTextContent('check Fern again in 2 days')
    expect(screen.queryByRole('button', { name: 'Done' })).not.toBeInTheDocument()
  })

  it('reads due times as UTC', async () => {
    await renderWith(task())
    expect(screen.getByText(/water · 1 day ago/)).toBeInTheDocument()
  })

  it('only offers "still wet" for watering', async () => {
    await renderWith(task({ task_type: 'fertilize' }))
    expect(screen.queryByRole('button', { name: 'Still wet' })).not.toBeInTheDocument()
  })

  it('offers the longer interval and applies it only when accepted', async () => {
    markDone.mockResolvedValue({ ...task(), suggested_frequency_days: 9, current_days: 7, in_winter: false })
    updateSchedule.mockResolvedValue({})
    await renderWith(task())
    await userEvent.click(screen.getByRole('button', { name: 'Done' }))
    const accept = await screen.findByRole('button', { name: 'Change to 9 days' })
    expect(updateSchedule).not.toHaveBeenCalled()
    await userEvent.click(accept)
    expect(updateSchedule).toHaveBeenCalledWith(1, 10, { frequency_days: 9 })
    await waitFor(() => expect(accept).not.toBeInTheDocument())
  })
})
