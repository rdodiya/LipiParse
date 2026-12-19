import Link from 'next/link';

export default function Landing() {
  return (
    <section className="hero" aria-labelledby="headline">
      <p className="eyebrow">LipiParse</p>
      <h1 id="headline">PDFs and scans in. Checked Excel out.</h1>
      <p className="lead">
        Upload a PDF or scan, see the original beside the extracted data, fix what OCR got wrong, then export to Excel, CSV or
        Markdown.
      </p>
      <Link className="btn btn-primary btn-lg" href="/workspace/">
        Upload a file
      </Link>
    </section>
  );
}
