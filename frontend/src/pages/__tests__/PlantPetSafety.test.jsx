import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import PlantDetailPage from '../PlantDetailPage'

vi.mock('../../api/plants', () => ({
  getPlant: vi.fn(), updatePlant: vi.fn(), deletePlant: vi.fn(), uploadPlantPhoto: vi.fn(),
}))
vi.mock('../../api/watering', () => ({ getSchedules: vi.fn().mockResolvedValue([]) }))
vi.mock('../../api/journal', () => ({ getEntries: vi.fn().mockResolvedValue([]) }))

import { getPlant } from '../../api/plants'

const open = () => render(
  <MemoryRouter initialEntries={['/plants/1']}>
    <Routes><Route path="/plants/:id" element={<PlantDetailPage />} /></Routes>
  </MemoryRouter>
)

describe('pet safety on the page of a plant', () => {
  it('says if it is toxic to pets, and who says so', async () => {
    const pets = { cats: 'toxic', dogs: 'toxic', source: 'NC State Extension', source_url: 'https://plants.example/monstera/' }
    getPlant.mockResolvedValue({ id: 1, name: 'Monty', species: 'Monstera deliciosa', pets })
    open()
    expect(await screen.findByText('🐾 Toxic to cats and dogs')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Source: NC State Extension' })).toHaveAttribute('href', pets.source_url)
  })

  it('does not call a plant safe that it knows nothing about', async () => {
    getPlant.mockResolvedValue({ id: 1, name: 'Mystery', species: 'Quercus robur', pets: null })
    open()
    expect(await screen.findByText("🐾 We don't know if it is toxic to cats or dogs")).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Source/ })).toBeNull()
  })
})
