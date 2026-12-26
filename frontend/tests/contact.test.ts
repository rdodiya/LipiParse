import { describe, expect, it } from 'vitest';
import { buildMailto, validateEnquiry, type Enquiry } from '@/lib/contact';

const enquiry = (over: Partial<Enquiry> = {}): Enquiry => ({
  firm: 'Shah & Co, Chartered Accountants',
  name: 'Asha Shah',
  email: 'asha@example.com',
  phone: '',
  pages: '',
  message: 'Bank statements for 40 clients.\nMostly Gujarati.',
  ...over,
});

describe('buildMailto', () => {
  it('addresses the configured email and percent-encodes subject and body', () => {
    const url = buildMailto('hello@example.org', enquiry({ phone: '+44 20 7946 0958', pages: '500 to 2,000' }));
    expect(url.startsWith('mailto:hello@example.org?subject=')).toBe(true);
    const q = new URLSearchParams(url.slice(url.indexOf('?') + 1));
    expect(q.get('subject')).toBe('LipiParse enquiry from Shah & Co, Chartered Accountants');
    expect(q.get('body')).toBe(
      'Firm: Shah & Co, Chartered Accountants\r\nName: Asha Shah\r\nEmail: asha@example.com\r\nPhone: +44 20 7946 0958\r\n' +
        'Pages per month: 500 to 2,000\r\n\r\nBank statements for 40 clients.\r\nMostly Gujarati.',
    );
    // nothing in the user's text can add a header or a recipient: &, ?, = and # are encoded, and spaces are %20, not +
    expect(url).not.toMatch(/[ \n]/);
    expect(url.match(/&/g)).toHaveLength(1);
    expect(url).toContain('Shah%20%26%20Co');
  });

  it('leaves out the optional lines when they are empty', () => {
    const body = new URLSearchParams(buildMailto('hello@example.org', enquiry()).split('?')[1]).get('body')!;
    expect(body).not.toMatch(/Phone|Pages per month/);
  });

  it('encodes text that tries to inject headers or recipients', () => {
    const url = buildMailto('hello@example.org', enquiry({ firm: 'X&cc=evil@example.com', message: 'hi&bcc=evil@example.com#x' }));
    const q = new URLSearchParams(url.split('?')[1]);
    expect([...q.keys()]).toEqual(['subject', 'body']);
  });

  it('refuses a configured address that is not a plain email address', () => {
    for (const to of ['', 'hello', 'a@b.org?cc=c@d.org', 'javascript:alert(1)//@x.org', 'a b@c.org']) {
      expect(() => buildMailto(to, enquiry())).toThrow();
    }
  });
});

describe('validateEnquiry', () => {
  it('accepts a complete enquiry with the optional fields empty', () => {
    expect(validateEnquiry(enquiry())).toEqual({});
  });

  it('names each missing or wrong field with a recovery', () => {
    const errors = validateEnquiry(enquiry({ firm: ' ', name: '', email: 'asha@', phone: 'call me', message: '' }));
    expect(Object.keys(errors).sort()).toEqual(['email', 'firm', 'message', 'name', 'phone']);
    expect(errors.email).toMatch(/name@example\.com/);
  });
});
