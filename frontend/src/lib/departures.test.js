import { departureOptions, firstOpenDeparture, nextDeparture, seatsLabel, todayISO, upcomingDepartures } from './departures';

const trek = { nextBatch: '2026-02-15', availableDates: ['2027-03-01', '2026-02-15', '2026-10-19', '2027-02-15'] };

test('drops past dates and sorts the rest', () => {
  expect(upcomingDepartures(trek, '2026-10-19')).toEqual(['2026-10-19', '2027-02-15', '2027-03-01']);
});

test('today counts as upcoming', () => {
  expect(nextDeparture(trek, '2026-10-19')).toBe('2026-10-19');
});

test('falls back to nextBatch when there are no availableDates', () => {
  expect(upcomingDepartures({ nextBatch: '2027-01-25' }, '2026-10-19')).toEqual(['2027-01-25']);
});

test('returns nothing when every date has passed', () => {
  expect(upcomingDepartures(trek, '2028-01-01')).toEqual([]);
  expect(nextDeparture({}, '2026-10-19')).toBeNull();
});

test('todayISO formats the local date', () => {
  expect(todayISO(new Date(2026, 0, 5))).toBe('2026-01-05');
});

describe('departureOptions', () => {
  const kedar = { id: 'kedarkantha-trek', availableDates: ['2027-02-22', '2027-02-15'] };
  const row = (departure_date, capacity, seats_booked, trek_id = 'kedarkantha-trek') => ({
    trek_id,
    departure_date,
    capacity,
    seats_booked,
  });

  test('falls back to trek dates with unknown seats before inventory loads', () => {
    expect(departureOptions(kedar, null, '2026-10-19')).toEqual([
      { date: '2027-02-15', seatsLeft: null, soldOut: false },
      { date: '2027-02-22', seatsLeft: null, soldOut: false },
    ]);
  });

  test('uses inventory rows for dates and seats left', () => {
    const inventory = [
      row('2027-03-01', 20, 20),
      row('2027-02-15', 20, 13),
      row('2026-01-01', 20, 0),
      row('2027-02-20', 20, 0, 'brahmatal-trek'),
    ];
    expect(departureOptions(kedar, inventory, '2026-10-19')).toEqual([
      { date: '2027-02-15', seatsLeft: 7, soldOut: false },
      { date: '2027-03-01', seatsLeft: 0, soldOut: true },
    ]);
  });

  test('never reports negative seats', () => {
    expect(departureOptions(kedar, [row('2027-02-15', 5, 9)], '2026-10-19')[0]).toEqual({
      date: '2027-02-15',
      seatsLeft: 0,
      soldOut: true,
    });
  });

  test('an empty inventory means nothing is bookable', () => {
    expect(departureOptions(kedar, [], '2026-10-19')).toEqual([]);
  });
});

test('firstOpenDeparture skips sold-out dates', () => {
  expect(
    firstOpenDeparture([
      { date: '2027-02-15', seatsLeft: 0, soldOut: true },
      { date: '2027-02-22', seatsLeft: 3, soldOut: false },
    ])
  ).toBe('2027-02-22');
  expect(firstOpenDeparture([{ date: '2027-02-15', seatsLeft: 0, soldOut: true }])).toBe('');
});

test('seatsLabel', () => {
  expect(seatsLabel({ seatsLeft: null })).toBeNull();
  expect(seatsLabel({ seatsLeft: 0, soldOut: true })).toBe('Sold out');
  expect(seatsLabel({ seatsLeft: 1, soldOut: false })).toBe('1 seat left');
  expect(seatsLabel({ seatsLeft: 12, soldOut: false })).toBe('12 seats left');
});
