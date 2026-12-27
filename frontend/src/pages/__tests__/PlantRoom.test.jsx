import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import AddPlantPage from '../AddPlantPage'
import PlantDetailPage from '../PlantDetailPage'

vi.mock('../../api/plants', () => ({
  createPlant: vi.fn().mockResolvedValue({ id: 5 }),
  searchSpecies: vi.fn().mockResolvedValue([]),
  getSpecies: vi.fn(),
  getWikiDescription: vi.fn(),
  getAiCare: vi.fn(),
  getPlants: vi.fn(),
  getPlant: vi.fn().mockResolvedValue({ id: 1, name: 'Fern' }),
  updatePlant: vi.fn(),
  deletePlant: vi.fn(),
  uploadPlantPhoto: vi.fn(),
}))
vi.mock('../../api/watering', () => ({ getSchedules: vi.fn().mockResolvedValue([]) }))
vi.mock('../../api/journal', () => ({ getEntries: vi.fn().mockResolvedValue([]) }))

import { createPlant, getPlants, updatePlant } from '../../api/plants'

describe('the room of a plant', () => {
  beforeEach(() => vi.clearAllMocks())

  it('is one you already use, if you like', async () => {
    getPlants.mockResolvedValue([{ id: 2, location: 'Office' }, { id: 3, location: null }])
    updatePlant.mockResolvedValue({ id: 1, name: 'Fern', location: 'Office' })
    render(
      <MemoryRouter initialEntries={['/plants/1']}>
        <Routes><Route path="/plants/:id" element={<PlantDetailPage />} /></Routes>
      </MemoryRouter>
    )
    await userEvent.click(await screen.findByRole('button', { name: '✏️' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Office' }))
    expect(screen.getByRole('button', { name: 'Office' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(updatePlant).toHaveBeenCalledWith('1', expect.objectContaining({ location: 'Office' }))
    expect(await screen.findByText('📍 Office')).toBeInTheDocument()
  })

  it('can still be typed when the ones in use could not be looked up', async () => {
    getPlants.mockRejectedValue(new Error('offline'))
    render(<MemoryRouter><AddPlantPage /></MemoryRouter>)
    await userEvent.type(screen.getByPlaceholderText(/My Monstera/), 'Basil')
    await userEvent.type(screen.getByLabelText('Room'), 'Balcony')
    await userEvent.click(screen.getByRole('button', { name: /^Add plant/ }))
    await waitFor(() => expect(createPlant).toHaveBeenCalledWith(expect.objectContaining({ location: 'Balcony' })))
  })
})
