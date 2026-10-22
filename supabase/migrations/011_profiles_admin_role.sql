-- Admin role for the /admin dashboard. The backend checks it with the service
-- role on every /api/admin request; the browser only reads it to show the link.
-- Users can't change it: 005 grants UPDATE on profiles only for the listed
-- profile columns, and the signup trigger never sets it.

ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'user';

ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_role_check;
ALTER TABLE public.profiles
  ADD CONSTRAINT profiles_role_check CHECK (role IN ('user', 'admin'));

-- Make someone an admin (run by hand in the SQL editor):
--   UPDATE public.profiles SET role = 'admin'
--   WHERE id = (SELECT id FROM auth.users WHERE email = 'you@example.com');

NOTIFY pgrst, 'reload schema';
