import axios from 'axios'

const client = axios.create({ baseURL: '/api/analytics', paramsSerializer: { indexes: null } })
const analysisClient = axios.create({ baseURL: '/api/analysis' })

const get = (path) => (params, signal) =>
  client.get(path, { params, signal }).then((response) => response.data)

export const api = {
  latestRun: (_params, signal) => analysisClient.get('/latest', { signal }).then((response) => response.data),
  overview: get('/overview'),
  dimensions: get('/dimensions'),
  report: get('/report'),
  reviews: get('/reviews'),
}
