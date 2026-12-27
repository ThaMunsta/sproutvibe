import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import AddPlantPage from '../AddPlantPage'

vi.mock('../../api/plants', () => ({
  createPlant: vi.fn().mockResolvedValue({ id: 5 }),
  searchSpecies: vi.fn(),
  getSpecies: vi.fn(),
  getWikiDescription: vi.fn(),
  getAiCare: vi.fn(),
}))
vi.mock('../../api/watering', () => ({ createSchedule: vi.fn().mockResolvedValue({}) }))

import { createPlant, searchSpecies, getSpecies, getWikiDescription, getAiCare } from '../../api/plants'
import { createSchedule } from '../../api/watering'

const species = {
  id: '1', common_name: 'Swiss cheese plant', scientific_name: 'Monstera deliciosa',
  source: 'inaturalist', description: 'A climbing plant.', watering_days: null,
}

async function pick(result = species) {
  searchSpecies.mockResolvedValue([result])
  getSpecies.mockResolvedValue(result)
  render(<MemoryRouter><AddPlantPage /></MemoryRouter>)
  await userEvent.type(screen.getByPlaceholderText(/Snake plant/), 'monstera')
  await userEvent.click(await screen.findByRole('button', { name: /Swiss cheese plant/ }))
}

describe('AddPlantPage care suggestions', () => {
  beforeEach(() => vi.clearAllMocks())

  it('saves the instructions that come with a suggestion', async () => {
    getAiCare.mockResolvedValue({ tasks: [{ task_type: 'water', frequency_days: 7, notes: 'Let the top dry out' }] })
    await pick()
    expect(await screen.findByText(/Let the top dry out/)).toBeInTheDocument()
    expect(screen.getByText('AI suggestion')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Add plant + 1 care task' }))
    await waitFor(() => expect(createSchedule).toHaveBeenCalledWith(5, {
      task_type: 'water', frequency_days: 7, notes: 'Let the top dry out',
    }))
  })

  it('says a key is missing instead of silently showing nothing', async () => {
    getAiCare.mockRejectedValue({ response: { status: 503 } })
    await pick()
    expect(await screen.findByRole('link', { name: 'add an AI provider key in Settings' })).toHaveAttribute('href', '/settings')
  })

  it('says when the provider failed', async () => {
    getAiCare.mockRejectedValue({ response: { status: 502 } })
    await pick()
    expect(await screen.findByText(/Couldn't get care suggestions/)).toBeInTheDocument()
  })

  it('credits Perenual for its own data', async () => {
    await pick({ ...species, source: 'perenual', watering_days: 7 })
    expect(await screen.findByText('From Perenual')).toBeInTheDocument()
    expect(getAiCare).not.toHaveBeenCalled()
  })

  const ours = {
    ...species, watering_days: 3, light: 'Bright light',
    care: [{ task_type: 'water', frequency_days: 7, notes: 'Top half dry' }, { task_type: 'fertilize', frequency_days: 30, notes: null }],
  }

  it.each([[true, 'Outdoor plant', 'open'], [false, 'House plant', null]])(
    'knows which plants live outside: %s', async (outdoors, label, saved) => {
      const found = { ...ours, outdoors, source: 'guide' }
      searchSpecies.mockResolvedValue([found])
      getSpecies.mockResolvedValue(found)
      render(<MemoryRouter><AddPlantPage /></MemoryRouter>)
      await userEvent.type(screen.getByPlaceholderText(/Snake plant/), 'monstera')
      expect(await screen.findByText(label)).toBeInTheDocument()
      await userEvent.click(screen.getByRole('button', { name: /Swiss cheese plant/ }))
      await screen.findByText('From our plant guide')
      expect(screen.getByLabelText('Indoors or outdoors')).toHaveDisplayValue(outdoors ? 'Outdoors' : 'Indoors')
      expect(!!screen.queryByText(/pot in usual summer weather/)).toBe(outdoors)
      await userEvent.click(screen.getByRole('button', { name: /Add plant \+/ }))
      expect(createPlant).toHaveBeenCalledWith(expect.objectContaining({ outdoors: saved }))
    })

  it('prefers our own advice for common house plants', async () => {
    await pick(ours)
    expect(await screen.findByText('From our plant guide')).toBeInTheDocument()
    expect(screen.getByText('☀️ Bright light')).toBeInTheDocument()
    expect(screen.getByText(/water every 7 days/)).toBeInTheDocument()
    expect(getAiCare).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Add plant + 2 care tasks' }))
    await waitFor(() => expect(createSchedule).toHaveBeenCalledTimes(2))
  })

  it('has that advice even when the plant database fails', async () => {
    searchSpecies.mockResolvedValue([ours])
    getSpecies.mockRejectedValue(new Error('offline'))
    getWikiDescription.mockRejectedValue(new Error('offline'))
    render(<MemoryRouter><AddPlantPage /></MemoryRouter>)
    await userEvent.type(screen.getByPlaceholderText(/Snake plant/), 'monstera')
    await userEvent.click(await screen.findByRole('button', { name: /Swiss cheese plant/ }))
    expect(await screen.findByText('From our plant guide')).toBeInTheDocument()
  })
})
