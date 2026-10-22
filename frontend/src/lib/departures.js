// Departure dates are 'YYYY-MM-DD' strings, so they compare correctly as text.

export function todayISO(now = new Date()) {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

// Bookable departures for a trek: today or later, earliest first.
export function upcomingDepartures(trek, today = todayISO()) {
  const dates = trek?.availableDates?.length
    ? trek.availableDates
    : trek?.nextBatch
      ? [trek.nextBatch]
      : [];
  return [...dates].filter((d) => d >= today).sort();
}

export function nextDeparture(trek, today = todayISO()) {
  return upcomingDepartures(trek, today)[0] || null;
}

// Shown as "N seats left" once a departure is this close to full.
export const FEW_SEATS = 10;

// Departures to offer for a trek, each with its seat count.
// `inventory` is the trek's rows from the departures table; when it hasn't
// loaded (null) we fall back to the dates in treksData with unknown seats,
// and the server still refuses full or unlisted departures at checkout.
export function departureOptions(trek, inventory, today = todayISO()) {
  if (!Array.isArray(inventory)) {
    return upcomingDepartures(trek, today).map((date) => ({ date, seatsLeft: null, soldOut: false }));
  }
  return inventory
    .filter((row) => row.trek_id === trek?.id && row.departure_date >= today)
    .map((row) => {
      const seatsLeft = Math.max((row.capacity || 0) - (row.seats_booked || 0), 0);
      return { date: row.departure_date, seatsLeft, soldOut: seatsLeft === 0 };
    })
    .sort((a, b) => a.date.localeCompare(b.date));
}

// Earliest departure that still has seats.
export function firstOpenDeparture(options) {
  return options.find((o) => !o.soldOut)?.date || '';
}

export function seatsLabel(option) {
  if (!option || option.seatsLeft === null) return null;
  if (option.soldOut) return 'Sold out';
  return option.seatsLeft === 1 ? '1 seat left' : `${option.seatsLeft} seats left`;
}
