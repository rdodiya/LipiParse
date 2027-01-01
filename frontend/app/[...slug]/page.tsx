import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import Icon from '@/components/Icon';
import JsonLd from '@/components/JsonLd';
import Markdown from '@/components/Markdown';
import { allPages, getPage } from '@/lib/content';
import { webPageLd } from '@/lib/jsonld';
import { OG_IMAGE, absUrl } from '@/lib/site';

// Static export: only the markdown files under content/ exist as pages; anything else is the 404 page.
export const dynamicParams = false;
export const generateStaticParams = () => allPages().map((p) => ({ slug: p.slug }));

const RELATED = [
  { href: '/bank-statements/', label: 'Bank statements' },
  { href: '/how-to/bank-statement-to-excel/', label: 'How to convert a bank statement' },
  { href: '/convert/pdf-to-excel/', label: 'Convert PDF to Excel' },
  { href: '/privacy/', label: 'Privacy' },
  { href: '/terms/', label: 'Terms' },
  { href: '/#contact', label: 'Contact us (firms)' },
];

type Props ={ params: Promise<{ slug: string[] }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const page = getPage((await params).slug);
  if (!page) return {};
  const url = absUrl(`/${page.slug.join('/')}/`);
  return {
    title: page.title,
    description: page.description,
    alternates: { canonical: url },
    openGraph: { type: 'article', title: `${page.title} | LipiParse`, description: page.description, url, siteName: 'LipiParse', images: [OG_IMAGE] },
  };
}

export default async function ContentPage({ params }: Props) {
  const page = getPage((await params).slug);
  if (!page) notFound();
  const here = `/${page.slug.join('/')}/`;
  return (
    <div className="wrap content">
      <JsonLd data={webPageLd({ title: page.title, description: page.description, path: here })} />
      <header className="content-head">
        {page.status && <span className={page.status === 'Planned' ? 'badge badge-outline' : 'badge'}>{page.status}</span>}
        <h1>{page.title}</h1>
        <p className="lead">{page.description}</p>
        {page.cta && (
          <Link className="btn btn-primary btn-lg" href={page.cta.href}>
            {page.cta.href.startsWith('/workspace') && <Icon name="upload" />}
            {page.cta.label}
          </Link>
        )}
      </header>
      <article className="card prose">
        <Markdown>{page.body}</Markdown>
      </article>
      <aside className="card aside" aria-label="Related">
        <div className="card-header"><p className="card-title">Related</p></div>
        <div className="card-content">
          <ul>
            {RELATED.filter((l) => l.href !== here).map((l) => (
              <li key={l.href}><Link className="link" href={l.href}>{l.label}</Link></li>
            ))}
          </ul>
        </div>
        <div className="card-footer"><p className="small muted">Your files and their data are stored encrypted, and kept for 30 days.</p></div>
      </aside>
    </div>
  );
}
