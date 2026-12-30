import { jsonLdText } from '@/lib/jsonld';

/** A JSON-LD block in the page HTML. It is data, not script: the CSP's script-src does not run it, and crawlers read it. */
export default function JsonLd({ data }: { data: object }) {
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdText(data) }} />;
}
