import { supabase } from './supabaseClient';

const BACKEND_URL = (process.env.REACT_APP_BACKEND_URL || '').replace(/\/$/, '');

export class AuthRequiredError extends Error {
  constructor(message = 'Please login to book this trek') {
    super(message);
    this.name = 'AuthRequiredError';
  }
}

async function getAccessToken() {
  const { data: { session }, error } = await supabase.auth.getSession();
  if (error) {
    throw new Error(error.message || 'Failed to read session.');
  }
  const token = session?.access_token;
  if (!token) {
    throw new AuthRequiredError();
  }
  return token;
}

async function parseResponse(res) {
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg || d.message).join(', ')
          : data.message || 'Request failed';
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return data;
}

// Call the backend with the signed-in user's Supabase token.
export async function apiRequest(
  method,
  path,
  { body, params, networkErrorMessage = 'Could not reach the server.' } = {}
) {
  if (!BACKEND_URL) throw new Error('Backend is not configured.');
  const accessToken = await getAccessToken();
  const query = params
    ? new URLSearchParams(
        Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
      ).toString()
    : '';
  let res;
  try {
    res = await fetch(`${BACKEND_URL}${path}${query ? `?${query}` : ''}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${accessToken}`,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error(networkErrorMessage);
  }
  return parseResponse(res);
}
