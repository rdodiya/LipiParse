'use client';

import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import Icon from '@/components/Icon';
import Mark from '@/components/Mark';
import { buildMailto, isEmail, MESSAGE_MAX, validateEnquiry, type Enquiry, type EnquiryErrors } from '@/lib/contact';
import { BASE_PATH } from '@/lib/site';

const EMPTY: Enquiry = { firm: '', name: '', email: '', phone: '', pages: '', message: '' };
const PAGES = ['Under 500', '500 to 2,000', '2,000 to 10,000', 'Over 10,000'];

/** `contactEmail` from public/config.json: a string once read ('' when not set), null while loading. */
function useContactEmail() {
  const [to, setTo] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    fetch(`${BASE_PATH}/config.json`)
      .then((r) => (r.ok ? r.json() : {}))
      .then((c: { contactEmail?: unknown }) => live && setTo(typeof c.contactEmail === 'string' && isEmail(c.contactEmail) ? c.contactEmail.trim() : ''))
      .catch(() => live && setTo(''));
    return () => { live = false; };
  }, []);
  return to;
}

/** Firms enquiry. No backend: a valid form opens the visitor's email app with the message filled in. */
export default function ContactForm() {
  const to = useContactEmail();
  const [form, setForm] = useState<Enquiry>(EMPTY);
  const [errors, setErrors] = useState<EnquiryErrors>({});
  const [sent, setSent] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const id = useId();
  const off = to === '';

  const set = (k: keyof Enquiry) => (e: { target: { value: string } }) => {
    setForm((f) => ({ ...f, [k]: e.target.value }));
    if (errors[k]) setErrors((x) => ({ ...x, [k]: undefined }));
  };

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!to) return;
    const found = validateEnquiry(form);
    setErrors(found);
    const first = Object.keys(found)[0];
    if (first) {
      formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
      return;
    }
    window.location.href = buildMailto(to, form); // a navigation, not a form post: nothing is sent to any server
    setSent(true);
  }

  const field = (k: keyof Enquiry, label: string, opts: { type?: string; autoComplete?: string; optional?: boolean; span?: boolean } = {}) => (
    <div className={opts.span ? 'field span-2' : 'field'}>
      <label htmlFor={`${id}-${k}`}>{label}{opts.optional && <span className="req"> (optional)</span>}</label>
      <input
        id={`${id}-${k}`}
        name={k}
        type={opts.type ?? 'text'}
        autoComplete={opts.autoComplete}
        value={form[k]}
        onChange={set(k)}
        disabled={off}
        aria-invalid={errors[k] ? true : undefined}
        aria-describedby={errors[k] ? `${id}-${k}-err` : undefined}
      />
      {errors[k] && <p id={`${id}-${k}-err`} className="field-error"><Mark kind="fail" />{errors[k]}</p>}
    </div>
  );

  return (
    <form ref={formRef} className="card card-content contact-form" noValidate onSubmit={submit} aria-label="Contact us">
      {field('firm', 'Firm name', { autoComplete: 'organization' })}
      {field('name', 'Your name', { autoComplete: 'name' })}
      {field('email', 'Email', { type: 'email', autoComplete: 'email' })}
      {field('phone', 'Phone', { type: 'tel', autoComplete: 'tel', optional: true })}
      <div className="field span-2">
        <label htmlFor={`${id}-pages`}>Pages per month, roughly<span className="req"> (optional)</span></label>
        <select id={`${id}-pages`} name="pages" value={form.pages} onChange={set('pages')} disabled={off}>
          <option value="">Not sure</option>
          {PAGES.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </div>
      <div className="field span-2">
        <label htmlFor={`${id}-message`}>Message</label>
        <textarea
          id={`${id}-message`}
          name="message"
          rows={5}
          maxLength={MESSAGE_MAX}
          placeholder="Which documents you handle, in which languages, and for how many clients"
          value={form.message}
          onChange={set('message')}
          disabled={off}
          aria-invalid={errors.message ? true : undefined}
          aria-describedby={errors.message ? `${id}-message-err` : undefined}
        />
        {errors.message && <p id={`${id}-message-err`} className="field-error"><Mark kind="fail" />{errors.message}</p>}
      </div>
      <div className="form-foot">
        <button type="submit" className="btn btn-primary" disabled={!to}><Icon name="mail" />Write to us</button>
        <p className="small muted" role="status">
          {off
            ? 'Enquiries are not set up yet. Please check back soon.'
            : sent
              ? `Your email app should open with the message ready to send. If nothing opens, write to ${to}.`
              : to
                ? 'This opens your email app with the message filled in. Nothing is sent until you send it.'
                : ''}
        </p>
      </div>
    </form>
  );
}
