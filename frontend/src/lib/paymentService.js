import { supabase } from './supabaseClient';

const BACKEND_URL = (process.env.REACT_APP_BACKEND_URL || '').replace(/\/$/, '');

export const VERIFY_FAILED_MESSAGE =
  'Payment succeeded but booking verification failed. Please contact support.';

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
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg || d.message).join(', ')
          : data.message || 'Request failed';
    throw new Error(message);
  }
  return data;
}

async function apiPost(path, body, networkErrorMessage = 'Could not reach payment server.') {
  if (!BACKEND_URL) throw new Error('Payment backend is not configured.');
  const headers = await authHeaders();
  let res;
  try {
    res = await fetch(`${BACKEND_URL}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(networkErrorMessage);
  }
  return parseResponse(res);
}

async function authHeaders() {
  const accessToken = await getAccessToken();
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${accessToken}`,
  };
}

// The server prices the order (trek price less any discount); the client
// never sends an amount.
export async function createPaymentOrder({ trekId, departureDate, couponCode }) {
  return apiPost('/api/payments/create-order', {
    trek_id: trekId,
    departure_date: departureDate || null,
    coupon_code: couponCode || null,
  });
}

// Check a discount code for a trek. Resolves to
// { code, original_amount, discount_amount, final_amount } in rupees.
export async function validateCoupon({ code, trekId }) {
  return apiPost('/api/coupons/validate', { code, trek_id: trekId }, 'Could not check this code.');
}

export async function verifyPayment({
  razorpayOrderId,
  razorpayPaymentId,
  razorpaySignature,
  trekId,
  amount,
  customerName,
  departureDate,
}) {
  try {
    return await apiPost(
      '/api/payments/verify',
      {
        razorpay_order_id: razorpayOrderId,
        razorpay_payment_id: razorpayPaymentId,
        razorpay_signature: razorpaySignature,
        trek_id: trekId,
        amount,
        customer_name: customerName,
        departure_date: departureDate,
      },
      VERIFY_FAILED_MESSAGE
    );
  } catch (err) {
    if (err instanceof AuthRequiredError) throw err;
    throw new Error(VERIFY_FAILED_MESSAGE);
  }
}

export function openRazorpayCheckout({
  order,
  trek,
  user,
  onVerified,
  onError,
}) {
  const keyId = process.env.REACT_APP_RAZORPAY_KEY_ID;
  if (!keyId) {
    onError(new Error('Razorpay is not configured.'));
    return;
  }

  const displayName =
    user?.profile?.full_name ||
    user?.user_metadata?.full_name ||
    user?.email?.split('@')[0] ||
    '';

  const configId =
    process.env.REACT_APP_RAZORPAY_CONFIG_ID || 'config_SsVsHAqPNmyksz';

  const options = {
    key: keyId,
    amount: order.amount,
    currency: order.currency || 'INR',
    name: 'TrailVista',
    description: trek?.name || 'TrailVista Booking',
    order_id: order.order_id,
    config_id: configId,
    prefill: {
      name: displayName,
      email: user?.email || '',
      contact: user?.profile?.phone || user?.phone || '',
    },
    handler: onVerified,
    // No in-modal "retry with another method" screen: a failed attempt closes
    // checkout and the page shows the error, so the user can start again cleanly.
    retry: { enabled: false },
    modal: {
      ondismiss: () => {
        // Closing after a failure is not a cancellation; keep the failure message.
        if (!failed) onError(new Error('Payment cancelled.'));
      },
    },
    theme: {
      color: '#0ea5e9',
    },
  };

  let failed = false;
  const isTestMode = keyId.startsWith('rzp_test_');
  const rzp = new window.Razorpay(options);
  rzp.on('payment.failed', (response) => {
    failed = true;
    let msg =
      response?.error?.description ||
      response?.error?.reason ||
      'Payment failed. Please try again.';
    if (isTestMode) {
      // Razorpay's documented test details; real UPI apps/QR codes can't pay in test mode.
      msg += ' (Test mode: use card 4100 2800 0000 1007 with any future expiry, any CVV and a 4-10 digit OTP, or UPI ID success@razorpay.)';
    }
    onError(new Error(msg));
    rzp.close();
  });
  rzp.open();
}
