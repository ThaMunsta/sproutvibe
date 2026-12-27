import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PlantDetailPage from '../PlantDetailPage'

vi.mock('../../api/plants', () => ({
  getPlant: vi.fn().mockResolvedValue({ id: 1, name: 'Fern' }), updatePlant: vi.fn(), deletePlant: vi.fn(), uploadPlantPhoto: vi.fn(),
}))
vi.mock('../../api/journal', () => ({ getEntries: vi.fn().mockResolvedValue([]) }))
vi.mock('../../api/watering', () => ({ getSchedules: vi.fn(), updateSchedule: vi.fn() }))

import { getPlant, updatePlant } from '../../api/plants'
import { getSchedules } from '../../api/watering'

const task = {
  id: 10, task_type: 'water', frequency_days: 7, notify_days_before: 0,
  next_due_at: '2026-01-01T00:00:00', snoozed_until: null, notes: null,
}

const open = () => render(
  <MemoryRouter initialEntries={['/plants/1']}>
    <Routes><Route path="/plants/:id" element={<PlantDetailPage />} /></Routes>
  </MemoryRouter>
)

describe('a plant that lives outside', () => {
  it('can move a plant outside, and shows its new due dates', async () => {
    const plant = { id: 1, name: 'Fern', species: null, location: null, outdoors: null, notes: null, photo_url: null }
    getPlant.mockResolvedValue(plant)
    updatePlant.mockResolvedValue({ ...plant, outdoors: 'covered' })
    getSchedules.mockResolvedValueOnce([task]).mockResolvedValue([{ ...task, follows_weather: true, rained_on: '2026-07-14' }])
    open()
    await userEvent.click(await screen.findByRole('button', { name: '✏️' }))
    expect(screen.queryByText(/Outdoors/, { selector: 'p' })).toBeNull()
    await userEvent.selectOptions(screen.getByLabelText('Indoors or outdoors'), 'Outdoors, under a roof')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(updatePlant).toHaveBeenCalledWith('1', expect.objectContaining({ outdoors: 'covered' }))
    expect(await screen.findByText('🌤️ Outdoors, under a roof')).toBeInTheDocument()
    expect(await screen.findByText('🌧️ Rain on Tuesday 14 July did the watering')).toBeInTheDocument()
    expect(screen.getByText('Every 7 days, adjusted to the weather')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Set your location in Settings' })).toBeNull()
  })

  it('asks for a location if the weather cannot count yet', async () => {
    getPlant.mockResolvedValue({ id: 1, name: 'Tom', outdoors: 'open' })
    getSchedules.mockResolvedValue([task])
    open()
    expect(await screen.findByRole('link', { name: 'Set your location in Settings' })).toHaveAttribute('href', '/settings')
  })
})
