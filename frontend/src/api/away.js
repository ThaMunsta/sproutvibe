import api from './client'

export const getAwayPlan = (leave, back) => api.get('/away', {
  params: { leave, back, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
}).then(r => r.data)
