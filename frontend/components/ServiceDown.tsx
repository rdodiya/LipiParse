export default function ServiceDown({ onRetry }: { onRetry: () => void }) {
  return (
    <section className="hero service-down" role="alert" aria-labelledby="down-title">
      <h2 id="down-title">Service unreachable</h2>
      <p className="lead">
        LipiParse could not reach its server. Your files are safe. Check your internet connection, then try again. If it keeps
        failing, the service may be down for a short time.
      </p>
      <button type="button" className="btn btn-primary" onClick={onRetry}>
        Retry
      </button>
    </section>
  );
}
