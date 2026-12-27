import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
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
}))

import { getDueTasks, markDone, snoozeSchedule } from '../../api/watering'

// Same shape as the API: UTC, no timezone suffix
const utc = (days) => new Date(Date.now() + days * 86400000).toISOString().replace('Z', '')
const task = (over = {}) => ({
  id: 10, plant_id: 1, task_type: 'water', frequency_days: 7,
  next_due_at: utc(-1), snoozed_until: null, ...over,
})

describe('DashboardPage due tasks', () => {
  beforeEach(() => vi.clearAllMocks())

  const renderWith = async (...tasks) => {
    getDueTasks.mockResolvedValue(tasks)
    render(<MemoryRouter><DashboardPage /></MemoryRouter>)
    await screen.findAllByRole('button', { name: 'Done' })
  }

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
})
