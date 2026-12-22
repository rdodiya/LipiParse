'use client';

import { useLayoutEffect, useRef, type ComponentProps } from 'react';

/** A nav whose current link ([aria-current="page"]) carries a sliding mark. It measures that link and sets --ix, --iy, --iw (width / 100),
 * --ih and --io on the nav; app/globals.css moves a pseudo-element with them (transform and opacity only). `watch` is what changes
 * when the current link does (the pathname). Transitions switch on one frame after the first placement, so the mark never slides in from the corner. */
export default function SlideNav({ watch, className, ...rest }: { watch: string } & ComponentProps<'nav'>) {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const nav = ref.current;
    if (!nav) return;
    const place = () => {
      const on = nav.querySelector<HTMLElement>('[aria-current="page"]');
      nav.style.setProperty('--io', on ? '1' : '0');
      if (!on) return;
      nav.style.setProperty('--ix', `${on.offsetLeft}px`);
      nav.style.setProperty('--iy', `${on.offsetTop}px`);
      nav.style.setProperty('--iw', String(on.offsetWidth / 100));
      nav.style.setProperty('--ih', `${on.offsetHeight}px`);
    };
    place();
    const frame = requestAnimationFrame(() => nav.setAttribute('data-slide', ''));
    const watcher = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(place); // web fonts arriving change link widths
    watcher?.observe(nav);
    return () => { cancelAnimationFrame(frame); watcher?.disconnect(); };
  }, [watch]);
  return <nav ref={ref} className={`${className ?? ''} slide`} {...rest} />;
}
