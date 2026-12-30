import axios from 'axios'

const client = axios.create({ baseURL: '/api/analytics', paramsSerializer: { indexes: null } })
const analysisClient = axios.create({ baseURL: '/api/analysis' })
const preprocessingClient = axios.create({ baseURL: '/api/preprocessing' })
const chatClient = axios.create({ baseURL: '/api/chat' })

const get = (path) => (params, signal) =>
  client.get(path, { params, signal }).then((response) => response.data)

export const api = {
  latestRun: (_params, signal) => analysisClient.get('/latest', { signal }).then((response) => response.data),
  overview: get('/overview'),
  dimensions: get('/dimensions'),
  report: get('/report'),
  reviews: get('/reviews'),
  preprocessingInspect: (_params, signal) => preprocessingClient.get('/inspect', { signal }).then((response) => response.data),
  preprocessingStatus: (_params, signal) => preprocessingClient.get('/status', { signal }).then((response) => response.data),
  preprocessingReport: (_params, signal) => preprocessingClient.get('/report', { signal }).then((response) => response.data),
  runPreprocessing: () => preprocessingClient.post('/run').then((response) => response.data),
  chatSuggestions: () => chatClient.get('/suggestions').then((response) => response.data),
  sendChat: (payload) => chatClient.post('/message', payload).then((response) => response.data),
  clearChatSession: (sessionId) => chatClient.delete(`/session/${encodeURIComponent(sessionId)}`),
}
