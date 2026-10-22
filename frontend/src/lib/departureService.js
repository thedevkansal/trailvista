import { supabase } from './supabaseClient';
import { todayISO } from './departures';

// Seat inventory for one trek's upcoming departures (public, read-only via RLS).
export async function fetchDepartures(trekId) {
  const { data, error } = await supabase
    .from('departures')
    .select('trek_id, departure_date, capacity, seats_booked')
    .eq('trek_id', trekId)
    .gte('departure_date', todayISO())
    .order('departure_date');
  if (error) throw error;
  return data || [];
}
