import { describe, it, expect, beforeEach, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PlantDetailPage from '../PlantDetailPage'

vi.mock('../../api/plants', () => ({
  getPlant: vi.fn().mockResolvedValue({ id: 1, name: 'Fern' }), updatePlant: vi.fn(), deletePlant: vi.fn(), uploadPlantPhoto: vi.fn(),
}))
vi.mock('../../api/journal', () => ({ getEntries: vi.fn().mockResolvedValue([]) }))
vi.mock('../../api/watering', () => ({ getSchedules: vi.fn(), updateSchedule: vi.fn() }))

import { getSchedules, updateSchedule } from '../../api/watering'

const task = {
  id: 10, task_type: 'water', frequency_days: 7, notify_days_before: 0,
  next_due_at: '2026-01-01T00:00:00', snoozed_until: null, notes: null,
}

const open = () => render(
  <MemoryRouter initialEntries={['/plants/1']}>
    <Routes><Route path="/plants/:id" element={<PlantDetailPage />} /></Routes>
  </MemoryRouter>
)

describe('winter on the page of a plant', () => {
  beforeEach(() => updateSchedule.mockReset())

  it('shows a task that is paused for winter as such, not as overdue', async () => {
    getSchedules.mockResolvedValue([{
      ...task, task_type: 'fertilize', frequency_days: 30, winter_days: null, auto_winter_days: 0, paused_until: '2027-03-01',
    }])
    open()
    expect(await screen.findByText(/Paused until March/)).toBeInTheDocument()
    expect(screen.getByText('Every 30 days, not in winter')).toBeInTheDocument()
    expect(screen.queryByText(/Overdue/)).toBeNull()
  })

  it('lets you pick your own interval for winter', async () => {
    const water = { ...task, winter_days: null, auto_winter_days: 9, paused_until: null }
    getSchedules.mockResolvedValue([water])
    updateSchedule.mockResolvedValue({ ...water, winter_days: 12 })
    open()
    await userEvent.click(await screen.findByText('Every 7 days, 9 in winter'))
    const choice = screen.getByLabelText('In winter')
    expect(choice).toHaveDisplayValue('automatic (every 9 days)')
    await userEvent.selectOptions(choice, 'every')
    const days = screen.getByLabelText('Days between in winter')
    fireEvent.change(days, { target: { value: '12' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(updateSchedule).toHaveBeenCalledWith('1', 10, {
      frequency_days: 7, winter_days: 12, notify_days_before: 0, notes: '',
    })
    expect(await screen.findByText('Every 7 days, 12 in winter')).toBeInTheDocument()
  })

  it('leaves winter out of it if winter mode is off', async () => {
    getSchedules.mockResolvedValue([{ ...task, winter_days: null, auto_winter_days: null, paused_until: null }])
    open()
    await userEvent.click(await screen.findByText('Every 7 days'))
    expect(screen.queryByLabelText('In winter')).toBeNull()
  })
})
