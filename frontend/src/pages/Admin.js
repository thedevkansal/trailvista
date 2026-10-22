import React, { useCallback, useEffect, useState } from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { CalendarDays, Loader2, Receipt, ShieldAlert, Tag } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { supabase } from '../lib/supabaseClient';
import { treks } from '../data/treksData';
import {
  couponPayload,
  createCoupon,
  createDeparture,
  deleteCoupon,
  describeDiscount,
  listBookings,
  listCoupons,
  listDepartures,
  updateCoupon,
  updateDepartureCapacity,
} from '../lib/adminService';

const TABS = [
  { id: 'bookings', label: 'Bookings', icon: Receipt },
  { id: 'departures', label: 'Departures', icon: CalendarDays },
  { id: 'coupons', label: 'Discount codes', icon: Tag },
];

const PAGE_SIZE = 50;
const trekName = Object.fromEntries(treks.map((t) => [t.id, t.name]));

const inputClass =
  'h-10 w-full rounded-xl border border-white/10 bg-[#020617] px-3 text-sm text-white placeholder:text-[#94A3B8]/60 hover:border-white/20 focus:border-[#F2A65A] focus:outline-none disabled:opacity-60';
const labelClass = 'mb-1.5 block text-xs font-semibold uppercase tracking-wide text-[#94A3B8]';
const cellClass = 'whitespace-nowrap px-4 py-3';

const formatDate = (iso, opts = { day: 'numeric', month: 'short', year: 'numeric' }) =>
  iso ? new Date(iso).toLocaleDateString('en-IN', opts) : '—';

const formatMoney = (amount) =>
  `₹${Number(amount || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;

const STATUS_STYLES = {
  confirmed: 'bg-emerald-400/10 text-emerald-300 border-emerald-400/20',
  paid: 'bg-emerald-400/10 text-emerald-300 border-emerald-400/20',
  overbooked: 'bg-amber-400/10 text-amber-200 border-amber-400/20',
  pending: 'bg-amber-400/10 text-amber-200 border-amber-400/20',
  cancelled: 'bg-red-400/10 text-red-300 border-red-400/20',
  failed: 'bg-red-400/10 text-red-300 border-red-400/20',
  refunded: 'bg-white/5 text-[#94A3B8] border-white/10',
};

const Pill = ({ status }) => (
  <span
    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
      STATUS_STYLES[status] || STATUS_STYLES.pending
    }`}
  >
    {status || 'unknown'}
  </span>
);

const ErrorNote = ({ children }) =>
  children ? (
    <p className="mt-3 flex items-start gap-2 text-sm text-red-400" role="alert">
      <ShieldAlert className="mt-0.5 h-4 w-4 flex-shrink-0" />
      <span>{children}</span>
    </p>
  ) : null;

const TrekSelect = ({ id, value, onChange, allLabel = 'All treks', required }) => (
  <select id={id} className={`${inputClass} cursor-pointer`} value={value} onChange={onChange} required={required}>
    {!required && <option value="">{allLabel}</option>}
    {required && <option value="">Choose a trek</option>}
    {treks.map((t) => (
      <option key={t.id} value={t.id}>
        {t.name}
      </option>
    ))}
  </select>
);

const Table = ({ head, children, empty }) => (
  <div className="overflow-x-auto rounded-2xl border border-white/10 bg-[#071827]">
    <table className="min-w-full text-left text-sm">
      <thead className="border-b border-white/10 text-xs uppercase tracking-wide text-[#94A3B8]">
        <tr>
          {head.map((h) => (
            <th key={h} scope="col" className="whitespace-nowrap px-4 py-3 font-semibold">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y divide-white/10 text-white">{children}</tbody>
    </table>
    {empty && <p className="px-4 py-10 text-center text-sm text-[#94A3B8]">{empty}</p>}
  </div>
);

/* ---------------- Bookings ---------------- */

const EMPTY_FILTERS = { trek_id: '', booking_status: '', coupon_code: '', departure_from: '', departure_to: '' };

const BookingsPanel = () => {
  const [draft, setDraft] = useState(EMPTY_FILTERS);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [rows, setRows] = useState([]);
  const [state, setState] = useState('loading'); // loading | ready | error
  const [error, setError] = useState(null);
  const [hasMore, setHasMore] = useState(false);

  const load = useCallback(
    async (offset) => {
      setState('loading');
      setError(null);
      try {
        const { bookings } = await listBookings({ ...filters, limit: PAGE_SIZE, offset });
        setRows((prev) => (offset ? [...prev, ...bookings] : bookings));
        setHasMore(bookings.length === PAGE_SIZE);
        setState('ready');
      } catch (err) {
        setError(err.message);
        setState('error');
      }
    },
    [filters]
  );

  useEffect(() => {
    load(0);
  }, [load]);

  const set = (key) => (e) => setDraft((d) => ({ ...d, [key]: e.target.value }));

  return (
    <div>
      <form
        className="grid grid-cols-1 gap-3 rounded-2xl border border-white/10 bg-[#071827] p-4 sm:grid-cols-2 lg:grid-cols-6"
        onSubmit={(e) => {
          e.preventDefault();
          setFilters(draft);
        }}
      >
        <div className="lg:col-span-2">
          <label htmlFor="f-trek" className={labelClass}>Trek</label>
          <TrekSelect id="f-trek" value={draft.trek_id} onChange={set('trek_id')} />
        </div>
        <div>
          <label htmlFor="f-status" className={labelClass}>Status</label>
          <select id="f-status" className={`${inputClass} cursor-pointer`} value={draft.booking_status} onChange={set('booking_status')}>
            <option value="">Any</option>
            {['confirmed', 'overbooked', 'pending', 'cancelled', 'refunded'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="f-coupon" className={labelClass}>Code</label>
          <input id="f-coupon" className={`${inputClass} uppercase`} value={draft.coupon_code} onChange={set('coupon_code')} placeholder="Any" />
        </div>
        <div>
          <label htmlFor="f-from" className={labelClass}>Departs from</label>
          <input id="f-from" type="date" className={inputClass} value={draft.departure_from} onChange={set('departure_from')} />
        </div>
        <div>
          <label htmlFor="f-to" className={labelClass}>Departs by</label>
          <input id="f-to" type="date" className={inputClass} value={draft.departure_to} onChange={set('departure_to')} />
        </div>
        <div className="flex gap-2 sm:col-span-2 lg:col-span-6">
          <button type="submit" className="tv-btn-primary h-10 px-5 text-sm">Apply filters</button>
          <button
            type="button"
            className="tv-btn-ghost h-10 px-5 text-sm"
            onClick={() => {
              setDraft(EMPTY_FILTERS);
              setFilters(EMPTY_FILTERS);
            }}
          >
            Reset
          </button>
        </div>
      </form>

      <ErrorNote>{error}</ErrorNote>

      <div className="mt-6">
        <Table
          head={['Booked', 'Customer', 'Trek', 'Departure', 'Paid', 'Status', 'Payment']}
          empty={state === 'ready' && rows.length === 0 ? 'No bookings match these filters.' : null}
        >
          {rows.map((b) => (
            <tr key={b.id}>
              <td className={`${cellClass} tv-num text-[#94A3B8]`}>{formatDate(b.created_at)}</td>
              <td className={cellClass}>
                <span className="block font-semibold">{b.customer?.full_name || 'No name'}</span>
                <span className="tv-num block text-xs text-[#94A3B8]">{b.customer?.phone || b.user_id.slice(0, 8)}</span>
              </td>
              <td className={cellClass}>{trekName[b.trek_id] || b.trek_id}</td>
              <td className={`${cellClass} tv-num`}>{formatDate(b.departure_date)}</td>
              <td className={`${cellClass} tv-num`}>
                {formatMoney(b.amount)}
                {b.coupon_code && (
                  <span className="block text-xs text-[#F2A65A]">
                    {b.coupon_code} · {formatMoney(b.discount_amount)} off
                  </span>
                )}
              </td>
              <td className={cellClass}><Pill status={b.booking_status} /></td>
              <td className={`${cellClass} font-mono text-xs text-[#94A3B8]`}>{b.razorpay_payment_id}</td>
            </tr>
          ))}
        </Table>
      </div>

      <div className="mt-4 flex items-center gap-3">
        {state === 'loading' && <Loader2 className="h-5 w-5 animate-spin text-[#94A3B8]" />}
        {state === 'ready' && hasMore && (
          <button type="button" className="tv-btn-ghost h-10 px-5 text-sm" onClick={() => load(rows.length)}>
            Load more
          </button>
        )}
      </div>
    </div>
  );
};

/* ---------------- Departures ---------------- */

const CapacityEditor = ({ departure, onSaved }) => {
  const [value, setValue] = useState(String(departure.capacity));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const changed = value !== String(departure.capacity);

  useEffect(() => setValue(String(departure.capacity)), [departure.capacity]);

  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onSaved(await updateDepartureCapacity(departure.id, value));
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} className="flex items-center gap-2">
      <label htmlFor={`cap-${departure.id}`} className="sr-only">Capacity</label>
      <input
        id={`cap-${departure.id}`}
        type="number"
        min={departure.seats_booked}
        max={500}
        className={`${inputClass} tv-num w-20`}
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <button type="submit" disabled={!changed || saving || value === ''} className="tv-btn-ghost h-10 px-4 text-xs">
        {saving ? 'Saving…' : 'Save'}
      </button>
      {error && <span className="max-w-[16rem] whitespace-normal text-xs text-red-400" role="alert">{error}</span>}
    </form>
  );
};

const DeparturesPanel = () => {
  const [trekId, setTrekId] = useState('');
  const [includePast, setIncludePast] = useState(false);
  const [rows, setRows] = useState([]);
  const [state, setState] = useState('loading');
  const [error, setError] = useState(null);
  const [form, setForm] = useState({ trekId: '', departureDate: '', capacity: '20' });
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState(null);

  const load = useCallback(async () => {
    setState('loading');
    setError(null);
    try {
      const { departures } = await listDepartures({ trekId, includePast });
      setRows(departures);
      setState('ready');
    } catch (err) {
      setError(err.message);
      setState('error');
    }
  }, [trekId, includePast]);

  useEffect(() => {
    load();
  }, [load]);

  const add = async (e) => {
    e.preventDefault();
    setAdding(true);
    setAddError(null);
    try {
      await createDeparture(form);
      setForm((f) => ({ ...f, departureDate: '' }));
      load();
    } catch (err) {
      setAddError(err.message);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="sm:w-72">
          <label htmlFor="d-trek" className={labelClass}>Trek</label>
          <TrekSelect id="d-trek" value={trekId} onChange={(e) => setTrekId(e.target.value)} />
        </div>
        <label className="flex h-10 items-center gap-2 text-sm text-[#94A3B8]">
          <input type="checkbox" checked={includePast} onChange={(e) => setIncludePast(e.target.checked)} className="accent-[#F2A65A]" />
          Show past departures
        </label>
      </div>

      <ErrorNote>{error}</ErrorNote>

      <div className="mt-6">
        <Table
          head={['Trek', 'Departure', 'Booked', 'Capacity', 'Seats left']}
          empty={state === 'ready' && rows.length === 0 ? 'No departures yet. Add one below.' : null}
        >
          {rows.map((d) => (
            <tr key={d.id}>
              <td className={cellClass}>{trekName[d.trek_id] || d.trek_id}</td>
              <td className={`${cellClass} tv-num`}>{formatDate(d.departure_date, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</td>
              <td className={`${cellClass} tv-num`}>{d.seats_booked}</td>
              <td className={cellClass}>
                <CapacityEditor
                  departure={d}
                  onSaved={(saved) => setRows((prev) => prev.map((r) => (r.id === saved.id ? saved : r)))}
                />
              </td>
              <td className={`${cellClass} tv-num`}>
                {d.seats_left === 0 ? <Pill status="cancelled" /> : d.seats_left}
              </td>
            </tr>
          ))}
        </Table>
        {state === 'loading' && <Loader2 className="mt-4 h-5 w-5 animate-spin text-[#94A3B8]" />}
      </div>

      <form onSubmit={add} className="mt-10 rounded-2xl border border-white/10 bg-[#071827] p-5">
        <h2 className="font-display text-xl font-medium text-white">Add a departure</h2>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <label htmlFor="n-trek" className={labelClass}>Trek</label>
            <TrekSelect id="n-trek" required value={form.trekId} onChange={(e) => setForm((f) => ({ ...f, trekId: e.target.value }))} />
          </div>
          <div>
            <label htmlFor="n-date" className={labelClass}>Date</label>
            <input id="n-date" type="date" required className={inputClass} value={form.departureDate} onChange={(e) => setForm((f) => ({ ...f, departureDate: e.target.value }))} />
          </div>
          <div>
            <label htmlFor="n-cap" className={labelClass}>Capacity</label>
            <input id="n-cap" type="number" min={0} max={500} required className={`${inputClass} tv-num`} value={form.capacity} onChange={(e) => setForm((f) => ({ ...f, capacity: e.target.value }))} />
          </div>
        </div>
        <button type="submit" disabled={adding} className="tv-btn-primary mt-4 h-10 px-5 text-sm">
          {adding ? 'Adding…' : 'Add departure'}
        </button>
        <ErrorNote>{addError}</ErrorNote>
      </form>
    </div>
  );
};

/* ---------------- Coupons ---------------- */

const EMPTY_COUPON = { code: '', discount_type: 'percent', discount_value: '', expires_at: '', max_uses: '', trek_id: '', active: true };

const couponToForm = (c) => ({
  code: c.code,
  discount_type: c.discount_type,
  discount_value: String(c.discount_value),
  // Edit by calendar day in India; the API turns a date into the end of that day.
  expires_at: c.expires_at ? new Date(c.expires_at).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }) : '',
  max_uses: c.max_uses == null ? '' : String(c.max_uses),
  trek_id: c.trek_id || '',
  active: c.active,
});

const CouponsPanel = () => {
  const [coupons, setCoupons] = useState([]);
  const [state, setState] = useState('loading');
  const [error, setError] = useState(null);
  const [form, setForm] = useState(EMPTY_COUPON);
  const [editingId, setEditingId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);

  const load = useCallback(async () => {
    setState('loading');
    try {
      const { coupons: rows } = await listCoupons();
      setCoupons(rows);
      setState('ready');
    } catch (err) {
      setError(err.message);
      setState('error');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const replace = (saved) => setCoupons((prev) => prev.map((c) => (c.id === saved.id ? saved : c)));
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const resetForm = () => {
    setForm(EMPTY_COUPON);
    setEditingId(null);
    setFormError(null);
  };

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      const payload = couponPayload(form);
      if (editingId) {
        const { code, ...changes } = payload;
        replace(await updateCoupon(editingId, changes));
      } else {
        const created = await createCoupon(payload);
        setCoupons((prev) => [created, ...prev]);
      }
      resetForm();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const toggle = async (coupon) => {
    setError(null);
    try {
      replace(await updateCoupon(coupon.id, { active: !coupon.active }));
    } catch (err) {
      setError(err.message);
    }
  };

  const remove = async (coupon) => {
    if (!window.confirm(`Delete ${coupon.code}? Bookings that used it keep the code.`)) return;
    setError(null);
    try {
      await deleteCoupon(coupon.id);
      setCoupons((prev) => prev.filter((c) => c.id !== coupon.id));
      if (editingId === coupon.id) resetForm();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <form onSubmit={submit} className="rounded-2xl border border-white/10 bg-[#071827] p-5">
        <h2 className="font-display text-xl font-medium text-white">
          {editingId ? `Edit ${form.code}` : 'New discount code'}
        </h2>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div>
            <label htmlFor="c-code" className={labelClass}>Code</label>
            <input id="c-code" required disabled={!!editingId} maxLength={32} className={`${inputClass} uppercase`} value={form.code} onChange={set('code')} placeholder="WINTER10" />
          </div>
          <div>
            <label htmlFor="c-type" className={labelClass}>Type</label>
            <select id="c-type" className={`${inputClass} cursor-pointer`} value={form.discount_type} onChange={set('discount_type')}>
              <option value="percent">Percent off</option>
              <option value="flat">Rupees off</option>
            </select>
          </div>
          <div>
            <label htmlFor="c-value" className={labelClass}>{form.discount_type === 'percent' ? 'Percent' : 'Rupees'}</label>
            <input id="c-value" type="number" required min="0.01" step="0.01" max={form.discount_type === 'percent' ? 100 : undefined} className={`${inputClass} tv-num`} value={form.discount_value} onChange={set('discount_value')} />
          </div>
          <div>
            <label htmlFor="c-expiry" className={labelClass}>Expires after</label>
            <input id="c-expiry" type="date" className={inputClass} value={form.expires_at} onChange={set('expires_at')} />
          </div>
          <div>
            <label htmlFor="c-max" className={labelClass}>Max uses</label>
            <input id="c-max" type="number" min={1} className={`${inputClass} tv-num`} value={form.max_uses} onChange={set('max_uses')} placeholder="No limit" />
          </div>
          <div>
            <label htmlFor="c-trek" className={labelClass}>Trek</label>
            <TrekSelect id="c-trek" value={form.trek_id} onChange={set('trek_id')} />
          </div>
        </div>
        <div className="mt-4 flex gap-2">
          <button type="submit" disabled={saving} className="tv-btn-primary h-10 px-5 text-sm">
            {saving ? 'Saving…' : editingId ? 'Save changes' : 'Create code'}
          </button>
          {editingId && (
            <button type="button" onClick={resetForm} className="tv-btn-ghost h-10 px-5 text-sm">Cancel</button>
          )}
        </div>
        <ErrorNote>{formError}</ErrorNote>
      </form>

      <ErrorNote>{error}</ErrorNote>

      <div className="mt-6">
        <Table
          head={['Code', 'Discount', 'Trek', 'Expires', 'Used', 'Status', '']}
          empty={state === 'ready' && coupons.length === 0 ? 'No discount codes yet.' : null}
        >
          {coupons.map((c) => (
            <tr key={c.id}>
              <td className={`${cellClass} font-mono font-semibold`}>{c.code}</td>
              <td className={`${cellClass} tv-num`}>{describeDiscount(c)}</td>
              <td className={cellClass}>{c.trek_id ? trekName[c.trek_id] || c.trek_id : 'All treks'}</td>
              <td className={`${cellClass} tv-num`}>{c.expires_at ? formatDate(c.expires_at) : 'Never'}</td>
              <td className={`${cellClass} tv-num`}>
                {c.times_used}
                <span className="text-[#94A3B8]"> / {c.max_uses ?? '∞'}</span>
              </td>
              <td className={cellClass}>
                <button
                  type="button"
                  onClick={() => toggle(c)}
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                    c.active ? STATUS_STYLES.confirmed : STATUS_STYLES.refunded
                  }`}
                  aria-label={`${c.active ? 'Pause' : 'Activate'} ${c.code}`}
                >
                  {c.active ? 'Active' : 'Paused'}
                </button>
              </td>
              <td className={`${cellClass} text-right`}>
                <button
                  type="button"
                  className="text-sm font-semibold text-white underline decoration-white/30 underline-offset-4 hover:decoration-white"
                  onClick={() => {
                    setEditingId(c.id);
                    setForm(couponToForm(c));
                    setFormError(null);
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                  }}
                >
                  Edit
                </button>
                <button type="button" className="ml-4 text-sm font-semibold text-red-400 hover:text-red-300" onClick={() => remove(c)}>
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </Table>
        {state === 'loading' && <Loader2 className="mt-4 h-5 w-5 animate-spin text-[#94A3B8]" />}
      </div>
    </div>
  );
};

/* ---------------- Page ---------------- */

const Admin = () => {
  const { user, loading: authLoading } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = TABS.some((t) => t.id === searchParams.get('tab')) ? searchParams.get('tab') : 'bookings';
  // Read the role fresh rather than waiting on AuthContext's profile load.
  // This only decides what to render; the API enforces the role itself.
  const [role, setRole] = useState(null); // null = loading
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return undefined;
    let active = true;
    setRole(null);
    supabase
      .from('profiles')
      .select('role')
      .eq('id', userId)
      .maybeSingle()
      .then(({ data }) => active && setRole(data?.role || 'user'));
    return () => {
      active = false;
    };
  }, [userId]);

  if (authLoading || (user && role === null)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#020617]">
        <Loader2 className="h-6 w-6 animate-spin text-[#94A3B8]" />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: `/admin?tab=${tab}` }} />;
  if (role !== 'admin') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#020617] px-4 pt-24 text-center">
        <div>
          <h1 className="font-display text-3xl font-medium tracking-tight text-white">Staff only</h1>
          <p className="mt-3 text-[#94A3B8]">This page is for TrailVista admins.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#020617] pb-24 pt-32 sm:pt-36">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <header>
          <p className="text-sm font-semibold text-[#F2A65A]">Admin</p>
          <h1 className="mt-1 font-display text-3xl font-medium tracking-tight text-white sm:text-4xl">Operations</h1>
        </header>

        <div role="tablist" aria-label="Admin sections" className="mt-8 flex gap-1 overflow-x-auto border-b border-white/10 scrollbar-hide">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                role="tab"
                aria-selected={active}
                aria-controls={`admin-panel-${id}`}
                id={`admin-tab-${id}`}
                onClick={() => setSearchParams({ tab: id }, { replace: true })}
                className={`relative flex flex-shrink-0 items-center gap-2 px-4 pb-4 pt-2 text-sm font-semibold ${
                  active ? 'text-white' : 'text-[#94A3B8] hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
                {active && (
                  <motion.span
                    layoutId="admin-tab-underline"
                    className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-[#F2A65A]"
                    transition={{ type: 'spring', stiffness: 420, damping: 36 }}
                  />
                )}
              </button>
            );
          })}
        </div>

        <section id={`admin-panel-${tab}`} role="tabpanel" aria-labelledby={`admin-tab-${tab}`} className="pt-8">
          {tab === 'departures' ? <DeparturesPanel /> : tab === 'coupons' ? <CouponsPanel /> : <BookingsPanel />}
        </section>
      </div>
    </div>
  );
};

export default Admin;
