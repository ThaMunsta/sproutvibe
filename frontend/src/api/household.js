import api from './client'

export const getHousehold = () => api.get('/household').then(r => r.data)
export const renameHousehold = (name) => api.patch('/household', { name }).then(r => r.data)
export const createInvite = () => api.post('/household/invites').then(r => r.data)
export const cancelInvite = (id) => api.delete(`/household/invites/${id}`)
export const joinHousehold = (code) => api.post('/household/join', { code }).then(r => r.data)
export const leaveHousehold = () => api.post('/household/leave').then(r => r.data)
export const removeMember = (id) => api.delete(`/household/members/${id}`).then(r => r.data)
