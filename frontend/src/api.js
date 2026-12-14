const base = (import.meta.env.VITE_AAHARSETU_API_BASE || '/api').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(status, detail) {
    super(Array.isArray(detail)
      ? detail.map(item => item.msg).join(' · ')
      : detail?.message || (typeof detail === 'string' ? detail : `Request failed (HTTP ${status}).`));
    this.status = status;
    this.code = detail?.code;
  }
}

async function request(path, { method = 'GET', body, optional = [], responseType = 'json' } = {}) {
  const headers = path.startsWith('/public/') ? {} : { 'X-Demo-User': 'lakshmi' };
  let payload = body;
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`${base}${path}`, {
      method, headers, body: payload, cache: 'no-store', signal: AbortSignal.timeout(90000),
    });
  } catch {
    throw new Error('The request did not receive a response. Refresh the workspace to check its saved state.');
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const error = new ApiError(response.status, data?.detail);
    if (optional.includes(error.code || response.status)) return null;
    throw error;
  }
  return responseType === 'blob' ? response.blob() : response.json();
}

const post = (path, body) => request(path, { method: 'POST', body });
const put = (path, body) => request(path, { method: 'PUT', body });
const batchPath = id => `/batches/${id}`;
const recipePath = product => `/products/${product}/recipe`;
const approvalPath = id => `/approvals/${id}`;

export const api = {
  maker: () => request('/me'),
  products: () => request('/products'),
  savedRecipe: product => request(recipePath(product), { optional: ['recipe_not_found'] }),
  case: () => request('/agent/case'),
  step: () => post('/agent/step'),
  packs: packs => post('/agent/input', { packs }),
  modules: () => request('/dev/modules', { optional: [404] }),
  priceList: () => request('/prices'),
  updatePrice: (name, price_per_kg) => put(`/prices/${encodeURIComponent(name)}`, { price_per_kg }),
  approval: id => request(approvalPath(id)),
  decide: (id, decision, payload) => post(approvalPath(id), { decision, payload }),
  talk: () => request('/voice/recipe', { optional: ['no_recipe_talk'] }),
  voiceTurn: (answer, input) => {
    const form = new FormData();
    if (typeof input === 'string') form.append('transcript', input);
    else form.append('audio', input);
    return post(answer ? '/voice/recipe/answer' : '/voice/recipe', form);
  },
  confirmRecipe: product_id => post('/voice/recipe/confirm', { product_id }),
  readback: () => request('/voice/recipe/readback', { responseType: 'blob' }),
  batches: product => request(`/batches?product_id=${product}`),
  recall: id => request(`${batchPath(id)}/recall`),
  buyers: id => request(`${batchPath(id)}/buyers`),
  draftRecall: (id, reason) => post(`${batchPath(id)}/recall`, { reason }),
  retryRecall: id => post(`${batchPath(id)}/recall/retry`),
  publicBatch: code => request(`/public/batch/${encodeURIComponent(code)}`),
};
