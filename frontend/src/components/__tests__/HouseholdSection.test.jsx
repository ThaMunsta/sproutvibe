import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import HouseholdSection from '../HouseholdSection'

vi.mock('../../api/household', () => ({
  getHousehold: vi.fn(), renameHousehold: vi.fn(), createInvite: vi.fn(), cancelInvite: vi.fn(),
  joinHousehold: vi.fn(), leaveHousehold: vi.fn(), removeMember: vi.fn(),
}))
import * as api from '../../api/household'

const alex = { id: 1, name: 'Alex', is_owner: true, is_you: true }
const sam = { id: 2, name: 'Sam', is_owner: false, is_you: false }
const alone = { id: 1, name: "Alex's household", is_owner: true, members: [alex], invites: [] }

describe('HouseholdSection', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.stubGlobal('confirm', vi.fn(() => true))
  })

  it('lets an owner create a code', async () => {
    api.getHousehold.mockResolvedValueOnce(alone).mockResolvedValue({
      ...alone, invites: [{ id: 5, code: 'K7QM4-XRPT2', expires_at: '2026-12-31T10:00:00' }],
    })
    render(<HouseholdSection />)
    await userEvent.click(await screen.findByRole('button', { name: 'Create code' }))
    expect(await screen.findByText('K7QM4-XRPT2')).toBeInTheDocument()
    expect(screen.getByText('Works until 31 Dec')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Cancel invite K7QM4-XRPT2' }))
    expect(api.cancelInvite).toHaveBeenCalledWith(5)
  })

  it('shows members their household without the owner controls', async () => {
    api.getHousehold.mockResolvedValue({
      ...alone, is_owner: false, members: [{ ...alex, is_you: false }, { ...sam, is_you: true }],
    })
    render(<HouseholdSection />)
    expect(await screen.findByRole('button', { name: 'Leave household' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create code' })).toBeNull()
    expect(screen.queryByRole('button', { name: /^Remove/ })).toBeNull()
    // Joining elsewhere means leaving first.
    expect(screen.queryByLabelText('Join another household')).toBeNull()
  })

  it('asks before removing someone', async () => {
    api.getHousehold.mockResolvedValue({ ...alone, members: [alex, sam] })
    confirm.mockReturnValueOnce(false)
    render(<HouseholdSection />)
    const remove = await screen.findByRole('button', { name: 'Remove Sam' })
    await userEvent.click(remove)
    expect(api.removeMember).not.toHaveBeenCalled()
    await userEvent.click(remove)
    expect(api.removeMember).toHaveBeenCalledWith(2)
  })

  it('shows why joining failed and keeps the code', async () => {
    api.getHousehold.mockResolvedValue(alone)
    api.joinHousehold.mockRejectedValue({ response: { data: { detail: 'Invalid invite code.' } } })
    render(<HouseholdSection />)
    await userEvent.type(await screen.findByLabelText('Join another household'), 'nope')
    await userEvent.click(screen.getByRole('button', { name: 'Join' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid invite code.')
    expect(screen.getByLabelText('Join another household')).toHaveValue('nope')
  })
})
