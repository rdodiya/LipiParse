// The firms enquiry form has no backend: submitting opens the visitor's email app with a message to `contactEmail`
// from public/config.json. Everything here is plain functions so it can be tested without a browser.

export interface Enquiry {
  firm: string;
  name: string;
  email: string;
  phone: string; // optional
  pages: string; // optional, a rough range
  message: string;
}
export type EnquiryErrors = Partial<Record<keyof Enquiry, string>>;

// Deliberately strict: no characters that could break out of the address part of a mailto: URL (?, &, #, %, /, spaces, quotes).
const EMAIL = /^[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/;
const PHONE = /^\+?[0-9 ()-]{7,20}$/;
export const MESSAGE_MAX = 1500; // mailto: links get unreliable when very long

export const isEmail = (s: string) => EMAIL.test(s.trim());

/** The problem with each field, in the user's words, with the recovery. Empty object when the enquiry can be sent. */
export function validateEnquiry(e: Enquiry): EnquiryErrors {
  const errors: EnquiryErrors = {};
  if (!e.firm.trim()) errors.firm = 'Enter your firm’s name.';
  if (!e.name.trim()) errors.name = 'Enter your name.';
  if (!e.email.trim()) errors.email = 'Enter your email address, so we can reply.';
  else if (!isEmail(e.email)) errors.email = 'Enter an email address like name@example.com.';
  if (e.phone.trim() && !PHONE.test(e.phone.trim())) errors.phone = 'Enter a phone number with digits only, for example +44 20 7946 0958, or leave it empty.';
  if (!e.message.trim()) errors.message = 'Tell us what you need, for example which documents and how many clients.';
  else if (e.message.length > MESSAGE_MAX) errors.message = `Keep the message under ${MESSAGE_MAX} characters.`;
  return errors;
}

/** A mailto: URL with subject and body percent-encoded (RFC 6068: CRLF line breaks). Throws if `to` is not a plain address. */
export function buildMailto(to: string, e: Enquiry): string {
  if (!isEmail(to)) throw new Error('contactEmail is not a plain email address');
  const lines = [
    `Firm: ${e.firm.trim()}`,
    `Name: ${e.name.trim()}`,
    `Email: ${e.email.trim()}`,
    ...(e.phone.trim() ? [`Phone: ${e.phone.trim()}`] : []),
    ...(e.pages ? [`Pages per month: ${e.pages}`] : []),
    '',
    e.message.trim(),
  ];
  const subject = `LipiParse enquiry from ${e.firm.trim()}`;
  const body = lines.join('\n').replace(/\r?\n/g, '\r\n');
  return `mailto:${to.trim()}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
