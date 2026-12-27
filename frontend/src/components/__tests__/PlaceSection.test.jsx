import { it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import PlaceSection from '../PlaceSection'

vi.mock('../../api/weather', () => ({ findPlaces: vi.fn(), getPlace: vi.fn(), setPlace: vi.fn(), removePlace: vi.fn() }))
import { findPlaces, getPlace, removePlace, setPlace } from '../../api/weather'

const nowhere = { name: null, updated_at: null }
const berlin = { name: 'Berlin, Germany', latitude: 52.5, longitude: 13.4 }

beforeEach(() => {
  vi.resetAllMocks()
  getPlace.mockResolvedValue(nowhere)
})

it('lets you choose where you live, and take that back', async () => {
  findPlaces.mockResolvedValueOnce([]).mockResolvedValue([berlin])
  setPlace.mockResolvedValue({ name: berlin.name, updated_at: null })
  removePlace.mockResolvedValue(nowhere)
  render(<PlaceSection />)
  await userEvent.type(screen.getByLabelText('Town or postcode'), ' berlin ')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByText(/Nothing found/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(findPlaces).toHaveBeenLastCalledWith('berlin')
  await userEvent.click(await screen.findByRole('button', { name: berlin.name }))
  expect(setPlace).toHaveBeenCalledWith(berlin)
  expect(await screen.findByText('📍 Berlin, Germany')).toBeInTheDocument()
  expect(screen.getByText(/Couldn't get the weather yet/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: berlin.name })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Remove location' }))
  expect(screen.queryByText('📍 Berlin, Germany')).toBeNull()
})

it('says when the weather was updated', async () => {
  getPlace.mockResolvedValue({ name: 'Berlin', updated_at: new Date().toISOString().replace('Z', '') })
  render(<PlaceSection />)
  expect(await screen.findByText(/^Updated less than a minute ago/)).toBeInTheDocument()
})

it('passes on why something failed', async () => {
  findPlaces.mockRejectedValue({ response: { data: { detail: "The weather service can't be reached right now." } } })
  render(<PlaceSection />)
  await userEvent.type(screen.getByLabelText('Town or postcode'), 'berlin')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("can't be reached right now")
})
