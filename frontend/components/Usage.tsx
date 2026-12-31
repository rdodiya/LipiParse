'use client';

import { usePlan, type Plan } from '@/lib/usePlan';

const count = new Intl.NumberFormat('en-IN');
const day = (s: string) => {
  const d = new Date(s);
  // A bare date is midnight UTC: format it in UTC so it does not slip a day west of Greenwich.
  return Number.isNaN(d.getTime()) ? null : new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: s.length === 10 ? 'UTC' : undefined }).format(d);
};

const NUMBERS: [keyof Plan, string][] = [
  ['scans_used', 'Scans used'],
  ['scans_left', 'Scans left'],
  ['pages_used', 'Pages used'],
  ['pages_left', 'Pages left'],
  ['trial_pages_left', 'Trial pages left'],
  ['max_pages_per_scan', 'Max pages per scan'],
];

/** What this user has used and has left, from GET /me/plan. Only the fields the service sent; nothing at all when it sent none. */
export default function Usage({ className = '' }: { className?: string }) {
  const plan = usePlan().data;
  if (!plan) return null;
  const rows = NUMBERS.flatMap(([k, label]) => (typeof plan[k] === 'number' ? [[label, count.format(plan[k] as number)]] : []));
  const ends = typeof plan.annual_until === 'string' ? day(plan.annual_until) : null;
  if (ends) rows.push(['Plan ends', ends]);
  if (rows.length === 0) return null;
  return (
    <div className={`usage ${className}`.trim()} role="group" aria-label="Usage">
      <p className="usage-title">Usage</p>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
    </div>
  );
}
