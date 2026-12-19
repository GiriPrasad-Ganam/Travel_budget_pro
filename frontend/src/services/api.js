import axios from 'axios';
import { getFirebaseIdToken } from './firebaseAuth';
import { getLocalIsoDate } from '../utils/formatters';

const rawApiBase = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
const API_BASE_URL = String(rawApiBase).trim().replace(/\/+$/, '');

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
});

api.interceptors.request.use(async (config) => {
  const token = await getFirebaseIdToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function extractErrorMessage(err) {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${d.loc?.slice(-1)[0] || 'field'}: ${d.msg}`).join(', ');
  }
  return err?.message || 'An unexpected error occurred.';
}

export const authApi = {
  getMe: () => api.get('/api/auth/me').then((r) => r.data),
  updateProfile: (data) => api.put('/api/auth/profile', data).then((r) => r.data),
  updateAlertSettings: (data) => api.put('/api/auth/settings/alerts', data).then((r) => r.data),
  updateNotificationSettings: (data) =>
    api.put('/api/auth/settings/notifications', data).then((r) => r.data),
  deleteAccount: () => api.delete('/api/auth/account').then((r) => r.data),
  checkHealth: () => api.get('/health').then((r) => r.data),
};

export const tripsApi = {
  list: (params) => api.get('/api/trips', { params }).then((r) => r.data),
  get: (id) => api.get(`/api/trips/${id}`).then((r) => r.data),
  create: (data) => api.post('/api/trips', data).then((r) => r.data),
  update: (id, data) => api.put(`/api/trips/${id}`, data).then((r) => r.data),
  remove: (id) => api.delete(`/api/trips/${id}`).then((r) => r.data),
  listSavedPlaces: (tripId) => api.get(`/api/trips/${tripId}/saved-places`).then((r) => r.data),
  savePlace: (tripId, data) =>
    api.post(`/api/trips/${tripId}/saved-places`, data).then((r) => r.data),
  removeSavedPlace: (tripId, placeId) =>
    api.delete(`/api/trips/${tripId}/saved-places/${placeId}`).then((r) => r.data),
};

export const placesApi = {
  autocomplete: (query) =>
    api.get('/api/places/autocomplete', { params: { query } }).then((r) => r.data),
  geocode: (query) => api.get('/api/places/geocode', { params: { query } }).then((r) => r.data),
  nearby: (params) =>
    api.get('/api/places/nearby', { params, timeout: 35000 }).then((r) => r.data),
  route: (params) => api.get('/api/places/route', { params }).then((r) => r.data),
};

export const locationsApi = {
  search: (q, limit = 7, signal) =>
    api
      .get('/api/locations/search', { params: { q, limit }, signal, timeout: 30000 })
      .then((r) => r.data),
};

export const expensesApi = {
  list: (params) => api.get('/api/expenses', { params }).then((r) => r.data),
  create: (data) => api.post('/api/expenses', data).then((r) => r.data),
  update: (id, data) => api.put(`/api/expenses/${id}`, data).then((r) => r.data),
  remove: (id) => api.delete(`/api/expenses/${id}`).then((r) => r.data),
};

export const budgetApi = {
  getTripBudget: (tripId, referenceDate = getLocalIsoDate()) =>
    api.get(`/api/budget/${tripId}`, { params: { referenceDate } }).then((r) => r.data),
  updateAllocations: (tripId, allocations) =>
    api.put(`/api/budget/${tripId}/allocations`, { allocations }).then((r) => r.data),
  resetAllocations: (tripId) =>
    api.post(`/api/budget/${tripId}/allocations/reset`).then((r) => r.data),
  predict: (tripId, referenceDate = getLocalIsoDate()) =>
    api.get(`/api/predict/${tripId}`, { params: { referenceDate } }).then((r) => r.data),
  notifications: () => api.get('/api/notifications').then((r) => r.data),
};

export const plannerApi = {
  getRecommendations: (params) => api.get('/api/recommendations', { params }).then((r) => r.data),
  generatePlan: (data) =>
    api.post('/api/recommendations/generate', data, { timeout: 35000 }).then((r) => r.data),
  recalculate: (data) => api.post('/api/recommendations/recalculate', data).then((r) => r.data),
  savePlan: (data) => api.post('/api/recommendations/save-plan', data).then((r) => r.data),
  convertCurrency: (params) =>
    api.get('/api/recommendations/currency/convert', { params }).then((r) => r.data),
};

export const pricingApi = {
  getStatus: () => api.get('/api/pricing/status').then((r) => r.data),
  searchHotels: (params) =>
    api.get('/api/pricing/hotels', { params, timeout: 30000 }).then((r) => r.data),
  searchFlights: (params) =>
    api.get('/api/pricing/flights', { params, timeout: 30000 }).then((r) => r.data),
  searchActivities: (params) =>
    api.get('/api/pricing/activities', { params, timeout: 30000 }).then((r) => r.data),
};

export const groupsApi = {
  list: (params) => api.get('/api/groups', { params }).then((r) => r.data),
  create: (data) => api.post('/api/groups', data).then((r) => r.data),
  update: (groupId, data) => api.put(`/api/groups/${groupId}`, data).then((r) => r.data),
  removeOrArchive: (groupId, archiveOnly = false) =>
    api.delete(`/api/groups/${groupId}`, { params: { archiveOnly } }).then((r) => r.data),
  restore: (groupId) => api.post(`/api/groups/${groupId}/restore`).then((r) => r.data),
  addMember: (groupId, memberName) =>
    api.post(`/api/groups/${groupId}/members`, { memberName }).then((r) => r.data),
  addExpense: (groupId, data) =>
    api.post(`/api/groups/${groupId}/expenses`, data).then((r) => r.data),
  getBalances: (groupId) => api.get(`/api/groups/${groupId}/balances`).then((r) => r.data),
  createSettlement: (groupId, data) =>
    api.post(`/api/groups/${groupId}/settlements`, data).then((r) => r.data),
  updateSettlement: (groupId, settlementId, data) =>
    api.put(`/api/groups/${groupId}/settlements/${settlementId}`, data).then((r) => r.data),
  deleteSettlement: (groupId, settlementId) =>
    api.delete(`/api/groups/${groupId}/settlements/${settlementId}`).then((r) => r.data),
  markSettled: (groupId, settlementId) =>
    api.post(`/api/groups/${groupId}/settlements/${settlementId}/settle`).then((r) => r.data),
};

export const receiptsApi = {
  scan: (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api
      .post('/api/receipts/scan', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data);
  },
};

export const analyticsApi = {
  getDashboardSummary: () => api.get('/api/analytics/dashboard/summary').then((r) => r.data),
  getTripAnalytics: (tripId) => api.get(`/api/analytics/${tripId}`).then((r) => r.data),
};

export default api;
