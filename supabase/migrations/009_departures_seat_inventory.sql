-- Seat inventory: one row per trek departure with its capacity and seats taken.
-- Seats are only taken by record_paid_booking() below, after a payment is
-- verified, so abandoned checkouts never hold a seat.
-- Apply this before deploying the backend that calls record_paid_booking.

CREATE TABLE IF NOT EXISTS public.departures (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  trek_id text NOT NULL,
  departure_date date NOT NULL,
  capacity integer NOT NULL CHECK (capacity >= 0),
  seats_booked integer NOT NULL DEFAULT 0 CHECK (seats_booked >= 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (trek_id, departure_date),
  CONSTRAINT departures_seats_within_capacity CHECK (seats_booked <= capacity)
);

-- Seats left are public (the trek page shows them); only the backend writes.
ALTER TABLE public.departures ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Departures are public" ON public.departures;
CREATE POLICY "Departures are public"
  ON public.departures FOR SELECT
  TO anon, authenticated
  USING (true);

REVOKE ALL ON public.departures FROM anon, authenticated;
GRANT SELECT ON public.departures TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.departures TO service_role;

CREATE INDEX IF NOT EXISTS bookings_trek_departure_idx
  ON public.bookings (trek_id, departure_date);

-- Current departures from frontend/src/data/treksData.js, 20 seats each.
-- Change capacities later from the admin dashboard.
INSERT INTO public.departures (trek_id, departure_date, capacity) VALUES
  ('kedarkantha-trek', '2027-02-15', 20),
  ('kedarkantha-trek', '2027-02-22', 20),
  ('kedarkantha-trek', '2027-03-01', 20),
  ('kedarkantha-trek', '2027-03-08', 20),
  ('brahmatal-trek', '2027-02-20', 20),
  ('brahmatal-trek', '2027-02-27', 20),
  ('brahmatal-trek', '2027-03-06', 20),
  ('brahmatal-trek', '2027-03-13', 20),
  ('hampta-pass-trek', '2027-06-10', 20),
  ('hampta-pass-trek', '2027-06-17', 20),
  ('hampta-pass-trek', '2027-06-24', 20),
  ('hampta-pass-trek', '2027-07-01', 20),
  ('valley-of-flowers-trek', '2027-07-15', 20),
  ('valley-of-flowers-trek', '2027-07-22', 20),
  ('valley-of-flowers-trek', '2027-07-29', 20),
  ('valley-of-flowers-trek', '2027-08-05', 20),
  ('kuari-pass-trek', '2027-04-20', 20),
  ('kuari-pass-trek', '2027-04-27', 20),
  ('kuari-pass-trek', '2027-05-04', 20),
  ('kuari-pass-trek', '2027-05-11', 20),
  ('kashmir-great-lakes-trek', '2027-07-20', 20),
  ('kashmir-great-lakes-trek', '2027-07-27', 20),
  ('kashmir-great-lakes-trek', '2027-08-03', 20),
  ('kashmir-great-lakes-trek', '2027-08-10', 20),
  ('chadar-trek', '2027-01-25', 20),
  ('chadar-trek', '2027-02-01', 20),
  ('chadar-trek', '2027-02-08', 20),
  ('roopkund-trek', '2027-05-15', 20),
  ('roopkund-trek', '2027-05-22', 20),
  ('roopkund-trek', '2027-06-05', 20),
  ('roopkund-trek', '2027-06-12', 20),
  ('bali-pass-trek', '2027-05-20', 20),
  ('bali-pass-trek', '2027-05-27', 20),
  ('bali-pass-trek', '2027-09-15', 20),
  ('bali-pass-trek', '2027-09-22', 20),
  ('stok-kangri-expedition', '2027-08-01', 20),
  ('stok-kangri-expedition', '2027-08-11', 20),
  ('stok-kangri-expedition', '2027-08-21', 20)
ON CONFLICT (trek_id, departure_date) DO NOTHING;

-- Count bookings made before seat tracking existed against their departure,
-- raising capacity where a date was already sold past 20.
UPDATE public.departures d
   SET seats_booked = b.n,
       capacity = GREATEST(d.capacity, b.n),
       updated_at = now()
  FROM (
    SELECT trek_id, departure_date, count(*)::integer AS n
      FROM public.bookings
     WHERE departure_date IS NOT NULL
       AND payment_status = 'paid'
       AND booking_status = 'confirmed'
     GROUP BY trek_id, departure_date
  ) b
 WHERE d.trek_id = b.trek_id
   AND d.departure_date = b.departure_date
   AND d.seats_booked = 0;

-- Records a verified payment as a booking and takes its seat in one
-- transaction. Idempotent on razorpay_payment_id: /verify and the webhook can
-- both call it for the same payment and only the first creates a booking.
-- When the departure has no seat left (two people paid for the last one), the
-- booking is still recorded, as 'overbooked', so staff can move or refund it.
CREATE OR REPLACE FUNCTION public.record_paid_booking(
  p_user_id uuid,
  p_trek_id text,
  p_amount numeric,
  p_currency text,
  p_order_id text,
  p_payment_id text,
  p_departure_date date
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

  INSERT INTO public.bookings (
    user_id, trek_id, amount, currency, razorpay_order_id, razorpay_payment_id,
    payment_status, booking_status, departure_date
  ) VALUES (
    p_user_id, p_trek_id, p_amount, p_currency, p_order_id, p_payment_id,
    'paid', v_status, p_departure_date
  )
  RETURNING * INTO v_booking;

  RETURN jsonb_build_object('booking', to_jsonb(v_booking), 'created', true);
END;
$$;

-- Backend only (service role); never callable from the browser.
REVOKE EXECUTE ON FUNCTION public.record_paid_booking(uuid, text, numeric, text, text, text, date)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.record_paid_booking(uuid, text, numeric, text, text, text, date)
  TO service_role;

NOTIFY pgrst, 'reload schema';
