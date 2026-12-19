import Link from 'next/link';

export default function NotFound() {
  return (
    <section className="hero">
      <h2>Page not found</h2>
      <p className="lead">That address does not exist. Go back to the start page.</p>
      <Link className="btn" href="/">
        Back to LipiParse
      </Link>
    </section>
  );
}
