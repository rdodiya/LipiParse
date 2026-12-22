import Icon from '@/components/Icon';

export default function ServiceDown({ onRetry }: { onRetry: () => void }) {
  return (
    <section className="state-page" role="alert" aria-labelledby="down-title">
      <div className="inner">
        <span className="empty-icon"><Icon name="cloud-off" /></span>
        <h2 id="down-title">Service unreachable</h2>
        <p>
          LipiParse could not reach its server. Your files are safe. Check your internet connection, then try again. If it keeps
          failing, the service may be down for a short time.
        </p>
        <button type="button" className="btn btn-primary" onClick={onRetry}>
          Retry
        </button>
      </div>
    </section>
  );
}
