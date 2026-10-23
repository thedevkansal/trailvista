/**
 * @jest-environment node
 */
// jsPDF needs TextEncoder, which the jsdom test environment lacks.
import { jsPDF } from 'jspdf';
import { brochureContent, formatDepartureDate, pdfSafe, renderBrochure } from './brochure';
import { treks } from '../data/treksData';

const kedar = treks.find((t) => t.id === 'kedarkantha-trek');

test('pdfSafe swaps characters the built-in PDF fonts cannot draw', () => {
  expect(pdfSafe('₹8,999 – what’s “included”…')).toBe('INR 8,999 - what\'s "included"...');
  expect(pdfSafe('Café · 5°C')).toBe('Café · 5°C');
  expect(pdfSafe('Snow ❄ peak')).toBe('Snow  peak');
  expect(pdfSafe(null)).toBe('');
});

test('formatDepartureDate ignores the viewer time zone', () => {
  expect(formatDepartureDate('2027-02-15')).toMatch(/Mon, 15 Feb,? 2027/);
});

test('brochureContent gathers itinerary, inclusions, price and dates', () => {
  const content = brochureContent(kedar, [
    { date: '2027-02-15', seatsLeft: 7, soldOut: false },
    { date: '2027-02-22', seatsLeft: 0, soldOut: true },
    { date: '2027-03-01', seatsLeft: null, soldOut: false },
  ]);

  expect(content.filename).toBe('kedarkantha-trek-brochure.pdf');
  expect(content.title).toBe('Kedarkantha Trek');
  expect(content.price).toBe('INR 8,999 per person, all inclusive');
  expect(content.itinerary).toHaveLength(6);
  expect(content.itinerary[0].title).toMatch(/Sankri/);
  // Kedarkantha has no custom inclusions, so the house defaults are used.
  expect(content.inclusions.length).toBeGreaterThan(3);
  expect(content.exclusions.length).toBeGreaterThan(3);
  expect(content.departures[0]).toMatch(/15 Feb,? 2027.*7 seats left/);
  expect(content.departures[1]).toMatch(/Sold out/);
  expect(content.departures[2]).not.toMatch(/seat/);
  expect(content.facts.map(([label]) => label)).toEqual(['Region', 'Duration', 'Difficulty', 'Highest point', 'Best season']);
});

test('renderBrochure produces a PDF with the trek content', () => {
  const doc = renderBrochure(jsPDF, brochureContent(kedar, [{ date: '2027-02-15', seatsLeft: 7, soldOut: false }]));
  const pdf = doc.output();

  expect(pdf.startsWith('%PDF-')).toBe(true);
  expect(doc.getNumberOfPages()).toBeGreaterThanOrEqual(2);
  for (const text of ['Kedarkantha Trek', 'INR 8,999 per person', 'Day by day', 'Juda Ka Talab', 'Upcoming departures']) {
    expect(pdf).toContain(text);
  }
  expect(pdf).toContain(`Page 1 of ${doc.getNumberOfPages()}`);
});

test('every trek renders a brochure', () => {
  for (const trek of treks) {
    expect(() => renderBrochure(jsPDF, brochureContent(trek, []))).not.toThrow();
  }
});
