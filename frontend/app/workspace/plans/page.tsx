'use client';

import { useQuery } from '@tanstack/react-query';
import Mark from '@/components/Mark';
import RequireScreen from '@/components/RequireScreen';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useConfig } from '@/lib/configContext';

export default function PlansPage() {
  return (
    <RequireScreen name="plans">
      <Plans />
    </RequireScreen>
  );
}

const count = new Intl.NumberFormat('en-IN');

function Plans() {
  const { api } = useAuth();
  const plans = useConfig()?.plans; // every price on this page comes from here
  const status = useQuery<{ trial_pages_left?: number }, ApiError>({
    queryKey: ['plan'],
    queryFn: () => api.get('/me/plan'),
    retry: false,
  });

  const price = (n: number) =>
    new Intl.NumberFormat('en-IN', { style: 'currency', currency: plans?.currency ?? 'INR', maximumFractionDigits: Number.isInteger(n) ? 0 : 2 }).format(n);
  const packs = plans?.packs ?? [];
  const left = status.data?.trial_pages_left;

  return (
    <>
      <div className="page-head"><h1>Plans</h1></div>
      <div className="plans">
        <section className="card" aria-labelledby="trial-h">
          <div className="card-header">
            <h2 className="card-title" id="trial-h">Free trial</h2>
            <span className="badge">Current</span>
          </div>
          <div className="card-content">
            {status.error ? (
              <p className="msg-fail"><Mark kind="fail" />Your trial pages could not be loaded. {status.error.message}</p>
            ) : typeof left === 'number' ? (
              <p className="meter muted">Trial pages left <span className="n">{count.format(left)}</span></p>
            ) : null}
            <p className="muted small">The trial is capped by pages, not only by time.</p>
          </div>
        </section>

        {packs.length === 0 && !plans?.annual ? (
          <section className="card span-2">
            <div className="card-header">
              <div>
                <h2 className="card-title">Plans and prices are not available yet.</h2>
                <p className="card-description">Buying online is not open yet.</p>
              </div>
            </div>
          </section>
        ) : (
          <>
            {packs.length > 0 && (
              <section className="card card-content" aria-labelledby="packs-h">
                <h2 className="card-title" id="packs-h">Page packs</h2>
                <table className="table" aria-label="Page packs">
                  <thead><tr><th className="num">Pages</th><th className="num">Price</th></tr></thead>
                  <tbody>
                    {packs.map((p) => (
                      <tr key={p.id}><td className="num">{count.format(p.pages)}</td><td className="num">{price(p.price)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
            {plans?.annual && (
              <section className="card card-content" aria-labelledby="annual-h">
                <h2 className="card-title" id="annual-h">Annual plan</h2>
                <p className="meter"><span className="n">{price(plans.annual.price)}</span><span className="muted">a year</span></p>
              </section>
            )}
            <p className="muted small" style={{ gridColumn: "1 / -1" }}>Buying online is not open yet.</p>
          </>
        )}
      </div>
    </>
  );
}
