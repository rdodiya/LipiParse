'use client';

import { useEffect } from 'react';

// What fades in as it scrolls into view on the landing page (DESIGN.md Motion 11 and 12). The CSS is in app/globals.css.
const TARGETS = '.band-head, .flow-step > *, .p2r, .types > .card, .type-list > li,.scripts > .card, .facts > .card, .firm-list li, .firms > form, .closing > *';

/** Scroll reveal that plays in both directions. Renders nothing. Does nothing without IntersectionObserver or under reduced motion.
 * Armed by the first scroll, so a page that is only loaded, printed, crawled or screenshotted shows everything. */
export default function Reveal() {
  useEffect(() => {
    if (!('IntersectionObserver' in window) || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const root = document.documentElement;
    const els = [...document.querySelectorAll<HTMLElement>(TARGETS)];
    els.forEach((el) => {
      el.dataset.r = '';
      el.style.setProperty('--d', `${([...(el.parentElement?.children ?? [])].indexOf(el) % 4) * 70}ms`);
    });
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      const el = e.target as HTMLElement;
      el.toggleAttribute('data-in', e.isIntersecting);
      if (!e.isIntersecting) el.style.setProperty('--dy', e.boundingClientRect.top < 0 ? '-16px' : '16px'); // re-enters from where it left
    }));
    els.forEach((el) => io.observe(el));
    const arm = () => root.setAttribute('data-reveal', '');
    window.addEventListener('scroll', arm, { once: true, passive: true });
    return () => {
      window.removeEventListener('scroll', arm);
      io.disconnect();
      root.removeAttribute('data-reveal');
      els.forEach((el) => { delete el.dataset.r; el.removeAttribute('data-in'); el.style.removeProperty('--d'); el.style.removeProperty('--dy'); });
    };
  }, []);
  return null;
}
