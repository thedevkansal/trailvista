import { trekDetails } from './trekDetails';
import { seatsLabel } from './departures';

// Per-trek PDF brochure, built in the browser from treksData plus the live
// departures on the page. jsPDF is loaded only when someone downloads one.

const CONTACT = 'hello@trailvista.com  ·  +91 98765 43210';

// jsPDF's built-in fonts only cover Latin-1, so swap the few characters our
// copy uses that they can't draw (₹ would print as garbage).
const REPLACEMENTS = [
  [/₹/g, 'INR '],
  [/[‘’]/g, "'"],
  [/[“”]/g, '"'],
  [/[–—]/g, '-'],
  [/…/g, '...'],
];

export function pdfSafe(text) {
  let out = String(text ?? '');
  for (const [pattern, replacement] of REPLACEMENTS) out = out.replace(pattern, replacement);
  // Anything else outside Latin-1 is dropped rather than drawn wrong.
  return out.replace(/[^\n\x20-\x7E\xA0-\xFF]/g, '');
}

// 'YYYY-MM-DD' as a calendar date, independent of the viewer's time zone.
export function formatDepartureDate(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function brochureContent(trek, departures = []) {
  const details = trekDetails(trek);
  return {
    filename: `${trek.id}-brochure.pdf`,
    title: trek.name,
    tagline: trek.shortDescription,
    facts: [
      ['Region', trek.location],
      ['Duration', trek.duration],
      ['Difficulty', trek.difficulty],
      ['Highest point', trek.maxAltitude],
      ['Best season', trek.bestSeason],
    ].filter(([, value]) => value),
    price: `INR ${Number(trek.price).toLocaleString('en-IN')} per person, all inclusive`,
    overview: trek.overview,
    highlights: details.highlights,
    itinerary: details.itinerary,
    inclusions: details.inclusions,
    exclusions: details.exclusions,
    thingsToCarry: details.thingsToCarry,
    safetyNotes: details.safetyNotes,
    departures: departures.map((option) => {
      const seats = seatsLabel(option);
      return seats ? `${formatDepartureDate(option.date)}  ·  ${seats}` : formatDepartureDate(option.date);
    }),
  };
}

const PAGE_W = 210;
const PAGE_H = 297;
const MARGIN = 18;
const TEXT_W = PAGE_W - MARGIN * 2;
const FOOTER_SPACE = 16;
const INK = [26, 18, 8];
const MUTED = [96, 88, 80];
const ACCENT = [224, 138, 60];
const PT_TO_MM = 0.3528;

export function renderBrochure(JsPDF, content) {
  const doc = new JsPDF({ unit: 'mm', format: 'a4' });
  let y = 0;

  const lineHeight = (size) => size * PT_TO_MM * 1.45;
  const setText = (size, style = 'normal', color = INK) => {
    doc.setFont('helvetica', style);
    doc.setFontSize(size);
    doc.setTextColor(...color);
  };
  const ensure = (height) => {
    if (y + height > PAGE_H - FOOTER_SPACE) {
      doc.addPage();
      y = MARGIN;
    }
  };
  const write = (text, { size = 10, style = 'normal', color = INK, indent = 0, after = 1.5 } = {}) => {
    setText(size, style, color);
    const lines = doc.splitTextToSize(pdfSafe(text), TEXT_W - indent);
    for (const line of lines) {
      ensure(lineHeight(size));
      doc.text(line, MARGIN + indent, y + size * PT_TO_MM);
      y += lineHeight(size);
    }
    y += after;
  };
  const heading = (text) => {
    ensure(18);
    y += 4;
    write(text, { size: 14, style: 'bold', after: 1 });
    doc.setDrawColor(...ACCENT);
    doc.setLineWidth(0.6);
    doc.line(MARGIN, y, MARGIN + 14, y);
    y += 4;
  };
  const bullets = (items) => {
    for (const item of items) {
      setText(10);
      ensure(lineHeight(10));
      doc.setFillColor(...ACCENT);
      doc.circle(MARGIN + 1.2, y + 2.1, 0.7, 'F');
      write(item, { indent: 5, after: 1 });
    }
  };

  // Cover band
  doc.setFillColor(...INK);
  doc.rect(0, 0, PAGE_W, 62, 'F');
  setText(9, 'bold', ACCENT);
  doc.text('TRAILVISTA  ·  TREK BROCHURE', MARGIN, 16);
  setText(26, 'bold', [255, 255, 255]);
  const titleLines = doc.splitTextToSize(pdfSafe(content.title), TEXT_W);
  doc.text(titleLines, MARGIN, 30);
  setText(10, 'normal', [235, 228, 220]);
  if (content.tagline) {
    doc.text(doc.splitTextToSize(pdfSafe(content.tagline), TEXT_W).slice(0, 2), MARGIN, 30 + titleLines.length * 10);
  }
  y = 72;

  // Key facts in a row, then price
  const colW = TEXT_W / content.facts.length;
  content.facts.forEach(([label, value], i) => {
    setText(8, 'bold', MUTED);
    doc.text(pdfSafe(label.toUpperCase()), MARGIN + i * colW, y);
    setText(10, 'bold');
    doc.text(doc.splitTextToSize(pdfSafe(value), colW - 3), MARGIN + i * colW, y + 5);
  });
  y += 16;
  write(content.price, { size: 13, style: 'bold', color: ACCENT, after: 2 });

  heading('Overview');
  write(content.overview);

  if (content.highlights.length) {
    heading('Highlights');
    bullets(content.highlights);
  }

  heading('Day by day');
  for (const day of content.itinerary) {
    ensure(lineHeight(10) * 3);
    write(`Day ${day.day}   ${day.title}`, { style: 'bold', after: 0.5 });
    write(day.description, { color: MUTED, after: 3 });
  }

  heading('Upcoming departures');
  if (content.departures.length) bullets(content.departures);
  else write('New dates are announced each season. Ask us about the next batch.', { color: MUTED });

  heading("What's included");
  bullets(content.inclusions);
  write('Not included', { style: 'bold', after: 1 });
  bullets(content.exclusions);

  heading('What to carry');
  bullets(content.thingsToCarry);

  heading('Safety');
  write(content.safetyNotes);

  // Footer on every page
  const pages = doc.getNumberOfPages();
  for (let page = 1; page <= pages; page += 1) {
    doc.setPage(page);
    setText(8, 'normal', MUTED);
    doc.text(pdfSafe(`TrailVista  ·  ${CONTACT}`), MARGIN, PAGE_H - 9);
    doc.text(`Page ${page} of ${pages}`, PAGE_W - MARGIN, PAGE_H - 9, { align: 'right' });
  }
  return doc;
}

export async function downloadBrochure(trek, departures) {
  const { jsPDF } = await import('jspdf');
  const content = brochureContent(trek, departures);
  renderBrochure(jsPDF, content).save(content.filename);
}
