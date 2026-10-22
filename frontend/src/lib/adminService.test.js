import { couponPayload, describeDiscount, isAdmin } from './adminService';

jest.mock('./apiClient', () => ({ apiRequest: jest.fn() }));

test('isAdmin reads the role from the loaded profile', () => {
  expect(isAdmin({ profile: { role: 'admin' } })).toBe(true);
  expect(isAdmin({ profile: { role: 'user' } })).toBe(false);
  expect(isAdmin({ profile: null })).toBe(false);
  expect(isAdmin({ role: 'admin' })).toBe(false);
  expect(isAdmin(null)).toBe(false);
});

test('couponPayload normalises the form', () => {
  expect(
    couponPayload({
      code: ' winter10 ',
      discount_type: 'percent',
      discount_value: '10',
      expires_at: '',
      max_uses: '',
      trek_id: '',
    })
  ).toEqual({
    code: 'WINTER10',
    discount_type: 'percent',
    discount_value: 10,
    expires_at: null,
    max_uses: null,
    trek_id: null,
    active: true,
  });

  expect(
    couponPayload({
      code: 'FLAT500',
      discount_type: 'flat',
      discount_value: '500',
      expires_at: '2027-03-31',
      max_uses: '25',
      trek_id: 'kedarkantha-trek',
      active: false,
    })
  ).toMatchObject({ expires_at: '2027-03-31', max_uses: 25, trek_id: 'kedarkantha-trek', active: false });
});

test('describeDiscount', () => {
  expect(describeDiscount({ discount_type: 'percent', discount_value: 12.5 })).toBe('12.5% off');
  expect(describeDiscount({ discount_type: 'flat', discount_value: '1500' })).toBe('₹1,500 off');
});
