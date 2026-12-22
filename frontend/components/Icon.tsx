// 16px line icons, drawn once here (the same set as the prototype). Decorative: the text beside each says the same.
const PATHS = {
  upload: 'M8 11V2.5M4.5 6L8 2.5 11.5 6M2.5 13.5h11',
  download: 'M8 2.5V11M4.5 7.5L8 11l3.5-3.5M2.5 13.5h11',
  search: 'M10.5 10.5L14 14M11.5 7a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0z',
  file: 'M3.5 1.5h6l3 3v10h-9z M9.5 1.5v3h3',
  eye: 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z M10 8a2 2 0 11-4 0 2 2 0 014 0z',
  trash: 'M2.5 4.5h11M6 4.5V2.5h4v2M4 4.5l.7 9h6.6l.7-9',
  undo: 'M3 6.5h6.5a3.5 3.5 0 010 7H6M3 6.5L5.5 4M3 6.5L5.5 9',
  history: 'M2.5 8a5.5 5.5 0 105.5-5.5A5.6 5.6 0 003.7 4.6M3.5 2v2.8h2.8M8 5v3.2l2 1.3',
  templates: 'M2.5 2.5h11v11h-11zM2.5 6h11M6 6v7.5',
  compare: 'M2.5 5.5h9M9 3l2.5 2.5L9 8M13.5 10.5h-9M7 8l-2.5 2.5L7 13',
  plans: 'M2 4h12v8.5H2zM2 7h12M4.5 10h2',
  settings: 'M2.5 4.5H8M11 4.5h2.5M8 4.5a1.5 1.5 0 103 0 1.5 1.5 0 10-3 0zM2.5 11.5H5M8 11.5h5.5M5 11.5a1.5 1.5 0 103 0 1.5 1.5 0 10-3 0z',
  sun: 'M11 8a3 3 0 11-6 0 3 3 0 016 0zM8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1',
  moon: 'M13.5 9.5A5.5 5.5 0 016.5 2.5a5.5 5.5 0 107 7z',
  menu: 'M2.5 4h11M2.5 8h11M2.5 12h11',
  x: 'M4 4l8 8M12 4l-8 8',
  right: 'M6 3.5L10.5 8 6 12.5',
  lock: 'M3.5 7h9v6.5h-9zM5.5 7V5a2.5 2.5 0 015 0v2',
  drive: 'M1.5 4.5a1 1 0 011-1h3.5l1.5 1.5h6a1 1 0 011 1v6.5a1 1 0 01-1 1h-11a1 1 0 01-1-1z',
  alert: 'M8 2L14.5 13.5h-13zM8 6.5v3M8 11.6v.1',
  plus: 'M8 3v10M3 8h10',
  save: 'M2.5 2.5h9l2 2v9h-11zM5 2.5v3.5h5V2.5M5 13.5V9.5h6v4',
  out: 'M6 2.5H3v11h3M10 5l3 3-3 3M13 8H6.5',
  'cloud-off': 'M2 2l12 12M5 5.6A3.5 3.5 0 004.5 12.5h7M11.6 6.2A3 3 0 0113 11.7M6.6 3.7A4 4 0 0111.5 6',
  clock: 'M13.5 8a5.5 5.5 0 11-11 0 5.5 5.5 0 0111 0zM8 5v3.2l2 1.3',
  pencil: 'M10.5 2.5l3 3-8 8h-3v-3z',
  mail: 'M1.5 3.5h13v9h-13zM1.5 4l6.5 5 6.5-5',
  building: 'M2.5 14.5v-12h7v12M9.5 6.5h4v8M1.5 14.5h13M5 5h2M5 8h2M5 11h2',
} as const;

export type IconName = keyof typeof PATHS;

export default function Icon({ name, className = '' }: { name: IconName; className?: string }) {
  return (
    <svg className={`i ${className}`.trim()} viewBox="0 0 16 16" aria-hidden="true">
      <path d={PATHS[name]} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** The LipiParse mark: a ruled sheet with a tick. Colours come from the theme (see .logo in globals.css). */
export function Logo({ className = 'logo' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 28 28" aria-hidden="true">
      <rect className="logo-bg" width="28" height="28" rx="7" />
      <path className="logo-lines" d="M7.5 9h13M7.5 14h7M7.5 19h5" strokeWidth="2" strokeLinecap="round" opacity=".7" />
      <path className="logo-tick" d="M15.5 18.5l2.6 2.6 5-6" fill="none" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
