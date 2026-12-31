import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import BuiltBy from '@/components/BuiltBy';
import { LINKEDIN_URL } from '@/lib/site';

afterEach(cleanup);

describe('Built by line', () => {
  it('has the email link, and no LinkedIn link while no address is set', () => {
    render(<BuiltBy linkedin="" />);
    expect(screen.getByText(/Built by rdodiya/)).toBeTruthy();
    const mail = screen.getByRole('link', { name: 'Email' });
    expect(mail.getAttribute('href')).toBe('mailto:rdodiya2601@gmail.com');
    expect(screen.queryByRole('link', { name: 'LinkedIn' })).toBeNull();
    expect(screen.getAllByRole('link')).toHaveLength(1);
  });

  it('adds a LinkedIn link that opens in a new tab without leaking the opener', () => {
    render(<BuiltBy linkedin="https://www.linkedin.com/in/example/" />);
    const link = screen.getByRole('link', { name: 'LinkedIn' });
    expect(link.getAttribute('href')).toBe('https://www.linkedin.com/in/example/');
    expect(link.getAttribute('target')).toBe('_blank');
    expect(link.getAttribute('rel')).toBe('noopener noreferrer');
    expect(screen.getAllByRole('link')).toHaveLength(2);
  });

  it('links the configured LinkedIn profile by default', () => {
    expect(LINKEDIN_URL).toMatch(/^https:\/\/www\.linkedin\.com\/in\//);
    render(<BuiltBy />);
    expect(screen.getByRole('link', { name: 'LinkedIn' }).getAttribute('href')).toBe(LINKEDIN_URL);
  });

  it('opens the email link in a new tab too, with the same rel', () => {
    render(<BuiltBy />);
    const mail = screen.getByRole('link', { name: 'Email' });
    expect(mail.getAttribute('target')).toBe('_blank');
    expect(mail.getAttribute('rel')).toBe('noopener noreferrer');
  });
});
