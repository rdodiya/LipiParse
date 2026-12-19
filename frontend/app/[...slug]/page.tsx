import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import Markdown from '@/components/Markdown';
import { allPages, getPage } from '@/lib/content';
import { absUrl } from '@/lib/site';

// Static export: only the markdown files under content/ exist as pages; anything else is the 404 page.
export const dynamicParams = false;
export const generateStaticParams = () => allPages().map((p) => ({ slug: p.slug }));

type Props = { params: Promise<{ slug: string[] }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const page = getPage((await params).slug);
  if (!page) return {};
  const url = absUrl(`/${page.slug.join('/')}/`);
  return {
    title: page.title,
    description: page.description,
    alternates: { canonical: url },
    openGraph: { type: 'article', title: `${page.title} | LipiParse`, description: page.description, url, siteName: 'LipiParse' },
  };
}

export default async function ContentPage({ params }: Props) {
  const page = getPage((await params).slug);
  if (!page) notFound();
  return (
    <div className="page-wrap wall">
      <div className="pane page-head">
        <h1>{page.title}</h1>
        <p className="lead">{page.description}</p>
        {page.cta && (
          <Link className="btn btn-primary" href={page.cta.href}>
            {page.cta.label}
          </Link>
        )}
      </div>
      <article className="pane prose">
        <Markdown>{page.body}</Markdown>
      </article>
    </div>
  );
}
