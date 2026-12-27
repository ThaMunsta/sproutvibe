import { it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PlantDetailPage from '../PlantDetailPage'

vi.mock('../../hooks/useAuth', () => ({ useAuth: () => ({ user: { name: 'Alex' } }) }))
vi.mock('../../api/plants', () => ({
  getPlant: vi.fn().mockResolvedValue({ id: 1, name: 'Fern' }), updatePlant: vi.fn(), deletePlant: vi.fn(), uploadPlantPhoto: vi.fn(),
}))
vi.mock('../../api/journal', () => ({ getEntries: vi.fn().mockResolvedValue([]) }))
vi.mock('../../api/watering', () => ({ getSchedules: vi.fn() }))
import { getSchedules } from '../../api/watering'

const task = (id, type, by) => ({
  id, task_type: type, frequency_days: 7, notify_days_before: 0, next_due_at: '2030-01-01T00:00:00', snoozed_until: null,
  // Same shape as the API: UTC, no timezone suffix
  last_done_at: new Date(Date.now() - 3600000).toISOString().replace('Z', ''), last_done_by: by,
})

it('says when somebody else did a task', async () => {
  getSchedules.mockResolvedValue([task(1, 'water', 'Sam'), task(2, 'fertilize', 'Alex'), task(3, 'mist', null)])
  render(
    <MemoryRouter initialEntries={['/plants/1']}>
      <Routes><Route path="/plants/:id" element={<PlantDetailPage />} /></Routes>
    </MemoryRouter>
  )
  expect(await screen.findByText('Sam did it about 1 hour ago')).toBeInTheDocument()
  expect(screen.getAllByText(/did it/)).toHaveLength(1)
})
