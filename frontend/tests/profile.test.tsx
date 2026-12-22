import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import Avatar, { Who } from '@/components/Avatar';
import { safePicture, userOf } from '@/lib/auth';
import { buildCsp } from '@/lib/csp';

afterEach(cleanup);

/** An unsigned JWT with these claims (display only; the server verifies real tokens). */
const jwt = (claims: object) => {
  const b64 = (s: string) => btoa(String.fromCharCode(...new TextEncoder().encode(s))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  return `${b64('{"alg":"none"}')}.${b64(JSON.stringify(claims))}.`;
};
const PHOTO = 'https://lh3.googleusercontent.com/a/ACg8ocJ-abc=s96-c';

describe('Google profile from the ID token', () => {
  it('reads email and picture', () => {
    expect(userOf(jwt({ email: 'asha@example.com', picture: PHOTO }))).toEqual({ email: 'asha@example.com', picture: PHOTO });
  });

  it('keeps a non-Latin email readable', () => {
    expect(userOf(jwt({ email: 'આશા@example.com' })).email).toBe('આશા@example.com');
  });

  it('drops a picture that is not https on Google’s photo host', () => {
    for (const bad of [
      'http://lh3.googleusercontent.com/a/x',
      'https://evil.example/a.png',
      'https://lh3.googleusercontent.com.evil.example/a',
      'https://user:pw@lh3.googleusercontent.com/a',
      'https://lh3.googleusercontent.com:8443/a',
      'javascript:alert(1)',
      'data:image/svg+xml,<svg/>',
      42,
    ]) {
      expect(safePicture(bad)).toBeUndefined();
      expect(userOf(jwt({ email: 'a@b.org', picture: bad })).picture).toBeUndefined();
    }
  });

  it('a token that is not a JWT is the dev user, with no picture', () => {
    expect(userOf('dev-token')).toEqual({ email: 'dev user' });
  });
});

describe('Avatar', () => {
  it('shows the photo without sending a referrer, over the initial', () => {
    const { container } = render(<Avatar user={{ email: 'asha@example.com', picture: PHOTO }} />);
    const img = container.querySelector('img')!;
    expect(img.getAttribute('src')).toBe(PHOTO);
    expect(img.getAttribute('referrerpolicy')).toBe('no-referrer');
    expect(img.getAttribute('alt')).toBe('');
    expect(container.textContent).toBe('A');
  });

  it('falls back to the initial when there is no photo or it fails to load', () => {
    const { container, rerender } = render(<Avatar user={{ email: 'asha@example.com' }} />);
    expect(container.querySelector('img')).toBeNull();
    expect(container.textContent).toBe('A');
    rerender(<Avatar user={{ email: 'asha@example.com', picture: PHOTO }} />);
    fireEvent.error(container.querySelector('img')!);
    expect(container.querySelector('img')).toBeNull();
    expect(container.textContent).toBe('A');
  });

  it('Who writes the email beside the picture', () => {
    const { container } = render(<Who user={{ email: 'asha@example.com', picture: PHOTO }} />);
    expect(container.textContent).toContain('asha@example.com');
  });
});

describe('CSP for profile photos', () => {
  it('allows images only from Google’s photo host, not every Google host', () => {
    const img = buildCsp({ apiOrigin: 'https://api.example.org', dev: false }).split(';').map((d) => d.trim()).find((d) => d.startsWith('img-src '))!;
    expect(img.split(' ').slice(1).sort()).toEqual(["'self'", 'blob:', 'data:', 'https://lh3.googleusercontent.com'].sort());
    expect(img).not.toContain('*');
  });
});
