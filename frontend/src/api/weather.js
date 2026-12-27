import api from './client'

export const getWeather = () => api.get('/weather').then(r => r.data)
export const findPlaces = (q) => api.get('/weather/places', { params: { q } }).then(r => r.data)
export const getPlace = () => api.get('/weather/place').then(r => r.data)
export const setPlace = (place) => api.put('/weather/place', place).then(r => r.data)
export const removePlace = () => api.delete('/weather/place').then(r => r.data)
