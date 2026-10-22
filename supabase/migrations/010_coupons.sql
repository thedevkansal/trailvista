-- Discount codes. Only the backend reads or writes them (service role), so
-- codes can't be listed from the browser. Requires 009_departures_seat_inventory.sql.

CREATE TABLE IF NOT EXISTS public.coupons (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9_-]{3,32}$'),
  discount_type text NOT NULL CHECK (discount_type IN ('percent', 'flat')),
  -- Percent off (0-100] or flat rupees off the trek price.
  discount_value numeric(10, 2) NOT NULL CHECK (discount_value > 0),
  expires_at timestamptz,
  max_uses integer CHECK (max_uses > 0),
  times_used integer NOT NULL DEFAULT 0 CHECK (times_used >= 0),
  -- NULL means the code works on every trek.
  trek_id text,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT coupons_percent_at_most_100 CHECK (discount_type <> 'percent' OR discount_value <= 100)
);

ALTER TABLE public.coupons ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.coupons FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.coupons TO service_role;

-- What each booking paid with: amount stays the amount actually charged.
ALTER TABLE public.bookings ADD COLUMN IF NOT EXISTS coupon_code text;
ALTER TABLE public.bookings ADD COLUMN IF NOT EXISTS discount_amount numeric NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS bookings_coupon_code_idx
  ON public.bookings (coupon_code) WHERE coupon_code IS NOT NULL;

-- Same as 009, plus the coupon on the booking and its use count. The use is
-- counted when the payment is recorded, not when the order is created, so
-- abandoned checkouts don't use up a code. Limits are checked at order time;
-- a payment already taken at the discounted price is always honoured.
DROP FUNCTION IF EXISTS public.record_paid_booking(uuid, text, numeric, text, text, text, date);

CREATE OR REPLACE FUNCTION public.record_paid_booking(
  p_user_id uuid,
  p_trek_id text,
  p_amount numeric,
  p_currency text,
  p_order_id text,
  p_payment_id text,
  p_departure_date date,
  p_coupon_code text DEFAULT NULL,
  p_discount_amount numeric DEFAULT 0
)
RETURNS jsonb
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
  v_booking public.bookings;
  v_status text := 'confirmed';
BEGIN
  -- Serialise concurrent calls for the same payment.
  PERFORM pg_advisory_xact_lock(hashtextextended('record_paid_booking:' || p_payment_id, 0));

  SELECT * INTO v_booking FROM public.bookings WHERE razorpay_payment_id = p_payment_id;
  IF FOUND THEN
    RETURN jsonb_build_object('booking', to_jsonb(v_booking), 'created', false);
  END IF;

  IF p_departure_date IS NOT NULL THEN
    -- The row lock makes concurrent bookings for one departure queue up, and
    -- each re-checks the seat count after the one before it commits.
    UPDATE public.departures
       SET seats_booked = seats_booked + 1, updated_at = now()
     WHERE trek_id = p_trek_id
       AND departure_date = p_departure_date
       AND seats_booked < capacity;
    IF NOT FOUND THEN
      v_status := 'overbooked';
    END IF;
  END IF;

  IF p_coupon_code IS NOT NULL THEN
    UPDATE public.coupons
       SET times_used = times_used + 1, updated_at = now()
     WHERE code = p_coupon_code;
  END IF;

  INSERT INTO public.bookings (
    user_id, trek_id, amount, currency, razorpay_order_id, razorpay_payment_id,
    payment_status, booking_status, departure_date, coupon_code, discount_amount
  ) VALUES (
    p_user_id, p_trek_id, p_amount, p_currency, p_order_id, p_payment_id,
    'paid', v_status, p_departure_date, p_coupon_code, COALESCE(p_discount_amount, 0)
  )
  RETURNING * INTO v_booking;

  RETURN jsonb_build_object('booking', to_jsonb(v_booking), 'created', true);
END;
$$;

REVOKE EXECUTE ON FUNCTION public.record_paid_booking(uuid, text, numeric, text, text, text, date, text, numeric)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.record_paid_booking(uuid, text, numeric, text, text, text, date, text, numeric)
  TO service_role;

NOTIFY pgrst, 'reload schema';
