// Trek content with house defaults for fields a trek in treksData doesn't
// set. Shared by the trek page and the PDF brochure so they never disagree.

const defaultItinerary = [
  { day: 1, title: 'Arrival and Base Camp', description: 'Arrive at the base location. Complete registration and briefing. Check equipment and meet your trek leader.' },
  { day: 2, title: 'Base Camp to Camp 1', description: 'Begin trekking through scenic trails. Gradual ascent with breaks. Reach Camp 1 and settle in for the night.' },
  { day: 3, title: 'Camp 1 to Camp 2', description: 'Continue ascending through diverse terrain. Experience changing landscapes.' },
  { day: 4, title: 'Camp 2 to Summit Camp', description: 'Trek to summit camp. Final preparations for summit push.' },
  { day: 5, title: 'Summit Day', description: 'Early morning summit attempt. Reach the peak and celebrate. Descend to lower camp.' },
  { day: 6, title: 'Descent and Return', description: 'Complete descent back to base. Celebrate completion.' }
];

const defaultInclusions = [
  'Accommodation in high-altitude adventure tents (twin/triple sharing)',
  'All vegetarian meals from dinner on Day 1 to breakfast on last day',
  'Certified trek leader, Wilderness First Aid responders, and support staff',
  'Emergency oxygen cylinders, medical stretches, and first-aid kits',
  'National park permits and forest entry fees',
  'High-quality camping gear (sleeping bags, mattresses, crampons/gaiters)'
];

const defaultExclusions = [
  'Transportation to and from the starting base camp',
  'Personal trekking gear (shoes, backpack, rain layers, trekking poles)',
  'Medical or travel insurance',
  'Personal porters to carry individual luggage',
  'Meals during transit to base village'
];

const defaultThingsToCarry = [
  'Waterproof high-ankle trekking shoes with good grip',
  '40-60L backpack with comfortable chest straps and rain cover',
  'Three layers of clothing (moisture-wicking thermals, fleece mid-layer, windproof hardshell)',
  'Polarized UV-protection sunglasses (critical for snow sections)',
  'Warm woolen beanie, balaclava, and sun cap',
  'Insulated thermos water bottles (2 liters minimum)',
  'LED Headlamp with fresh backup battery cells'
];

const defaultSafetyNotes =
  'Acclimatization hikes are strictly mandatory. We carry oxygen cylinders and first aid kits on every batch.';

export function trekDetails(trek) {
  return {
    itinerary: trek.itinerary || defaultItinerary,
    inclusions: trek.inclusions || defaultInclusions,
    exclusions: trek.exclusions || defaultExclusions,
    thingsToCarry: trek.thingsToCarry || defaultThingsToCarry,
    safetyNotes: trek.safetyNotes || defaultSafetyNotes,
    highlights: trek.whatMakesSpecial || [],
  };
}
