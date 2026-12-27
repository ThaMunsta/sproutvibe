import { it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import WinterSection from '../WinterSection'

const signIn = vi.fn()
vi.mock('../../hooks/useAuth', () => ({ useAuth: () => ({ user: { name: 'Alex', winter: 'off' }, signIn }) }))
vi.mock('../../api/auth', () => ({ setWinter: vi.fn() }))
import { setWinter } from '../../api/auth'

beforeEach(() => vi.clearAllMocks())

it('saves which months are winter', async () => {
  const updated = { name: 'Alex', winter: 'south' }
  setWinter.mockResolvedValue(updated)
  render(<WinterSection />)
  expect(screen.getByLabelText('Winter mode')).toHaveDisplayValue('Off')
  await userEvent.selectOptions(screen.getByLabelText('Winter mode'), 'May to August')
  expect(setWinter).toHaveBeenCalledWith('south')
  expect(await screen.findByRole('status')).toHaveTextContent('Due dates are up to date')
  expect(signIn).toHaveBeenCalledWith(null, updated)
})

it('says so if that failed', async () => {
  setWinter.mockRejectedValue(new Error('offline'))
  render(<WinterSection />)
  await userEvent.selectOptions(screen.getByLabelText('Winter mode'), 'November to February')
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(signIn).not.toHaveBeenCalled()
})
