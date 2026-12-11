const BASE = '/api'
let token = ''
export const setToken = (t) => { token = t }

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    options = { ...options, body: JSON.stringify(options.json) }
  }
  const res = await fetch(BASE + path, { ...options, headers })
  if (res.status === 204) return null
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg
    const err = new Error(detail || `Request failed (${res.status})`)
    err.status = res.status
    throw err
  }
  return data
}

export const api = {
  health: () => request('/health'),
  workspaces: () => request('/workspaces'),
  createWorkspace: (name) => request('/workspaces', { method: 'POST', json: { name } }),
  deleteWorkspace: (id) => request(`/workspaces/${id}`, { method: 'DELETE' }),
  documents: (id) => request(`/workspaces/${id}/documents`),
  upload: (id, files) => {
    const form = new FormData()
    for (const f of files) form.append('files', f)
    return request(`/workspaces/${id}/documents`, { method: 'POST', body: form })
  },
  samples: (id) => request(`/workspaces/${id}/samples`, { method: 'POST' }),
  deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  ask: (id, question, mode) => request(`/workspaces/${id}/ask`, { method: 'POST', json: { question, mode } }),
  history: (id) => request(`/workspaces/${id}/history`),
  stats: (id) => request(`/workspaces/${id}/stats`),
  feedback: (qid, value) => request(`/queries/${qid}/feedback`, { method: 'POST', json: { value } }),
}
