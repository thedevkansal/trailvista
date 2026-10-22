import { apiRequest } from './apiClient';

// Admin dashboard calls. The backend checks the admin role on every request;
// the client-side role check only decides whether to show the page.

export const isAdmin = (user) => user?.profile?.role === 'admin';

export const listBookings = (filters = {}) => apiRequest('GET', '/api/admin/bookings', { params: filters });

export const listDepartures = ({ trekId, includePast } = {}) =>
  apiRequest('GET', '/api/admin/departures', {
    params: { trek_id: trekId, include_past: includePast ? 'true' : undefined },
  });

export const createDeparture = ({ trekId, departureDate, capacity }) =>
  apiRequest('POST', '/api/admin/departures', {
    body: { trek_id: trekId, departure_date: departureDate, capacity: Number(capacity) },
  });

export const updateDepartureCapacity = (id, capacity) =>
  apiRequest('PATCH', `/api/admin/departures/${id}`, { body: { capacity: Number(capacity) } });

export const listCoupons = () => apiRequest('GET', '/api/admin/coupons');

export const createCoupon = (coupon) => apiRequest('POST', '/api/admin/coupons', { body: coupon });

export const updateCoupon = (id, changes) => apiRequest('PATCH', `/api/admin/coupons/${id}`, { body: changes });

export const deleteCoupon = (id) => apiRequest('DELETE', `/api/admin/coupons/${id}`);

// Form values to the API's coupon shape: blank optional fields become null.
export function couponPayload(form) {
  return {
    code: form.code.trim().toUpperCase(),
    discount_type: form.discount_type,
    discount_value: Number(form.discount_value),
    expires_at: form.expires_at || null,
    max_uses: form.max_uses === '' || form.max_uses == null ? null : Number(form.max_uses),
    trek_id: form.trek_id || null,
    active: form.active ?? true,
  };
}

export function describeDiscount(coupon) {
  const value = Number(coupon.discount_value);
  return coupon.discount_type === 'percent'
    ? `${value}% off`
    : `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 2 })} off`;
}
