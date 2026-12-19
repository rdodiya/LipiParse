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
      <h1 className="view-title">Plans</h1>
      <div className="up-wall">
        <section className="pane" aria-labelledby="trial-h">
          <h2 className="pane-h" id="trial-h">Free trial</h2>
          {status.error ? (
            <p className="msg-fail small"><Mark kind="fail" />Your trial pages could not be loaded. {status.error.message}</p>
          ) : typeof left === 'number' ? (
            <p>Trial pages left: <strong className="strong">{count.format(left)}</strong></p>
          ) : null}
          <p className="muted small">The trial is capped by pages, not only by time.</p>
        </section>

        {packs.length === 0 && !plans?.annual ? (
          <p className="pane">Plans and prices are not available yet.</p>
        ) : (
          <>
            {packs.length > 0 && (
              <section className="pane" aria-labelledby="packs-h">
                <h2 className="pane-h" id="packs-h">Page packs</h2>
                <table className="plain" aria-label="Page packs">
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
              <section className="pane" aria-labelledby="annual-h">
                <h2 className="pane-h" id="annual-h">Annual plan</h2>
                <p>{price(plans.annual.price)} a year</p>
              </section>
            )}
            <p className="muted small">Buying online is not open yet.</p>
          </>
        )}
      </div>
    </>
  );
}
