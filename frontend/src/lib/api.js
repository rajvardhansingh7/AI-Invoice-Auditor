import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || '';

const api = axios.create({
  baseURL: `${API_BASE}/api/v1`,
  headers: { 'Content-Type': 'application/json' },
});

export const invoiceApi = {
  upload: (files, onProgress) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    return api.post('/invoices/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: onProgress,
    });
  },
  list: (params) => api.get('/invoices/', { params }),
  get: (id) => api.get(`/invoices/${id}`),
  triggerAudit: (id) => api.post(`/invoices/${id}/audit`),
  getAudit: (id) => api.get(`/invoices/${id}/audit`),
  downloadReport: (id) =>
    api.get(`/invoices/${id}/report`, { responseType: 'blob' }),
};

export const dashboardApi = {
  summary: () => api.get('/dashboard/summary'),
  vendors: (params) => api.get('/dashboard/vendors', { params }),
  overchargesByVendor: (limit = 10) =>
    api.get('/dashboard/overcharges-by-vendor', { params: { limit } }),
  discrepancyTypes: () => api.get('/dashboard/discrepancy-types'),
};

export const rateCardApi = {
  create: (data) => api.post('/rate-cards/', data),
  list: (vendor) => api.get('/rate-cards/', { params: { vendor } }),
};

export function auditStreamUrl(invoiceId) {
  return `${API_BASE}/api/v1/invoices/${invoiceId}/audit/stream`;
}

export default api;
