import Link from 'next/link';
import ReactMarkdown from 'react-markdown';

/** Renders our own markdown (no raw HTML). In-app links go through next/link so the base path is added; others open as plain links. */
export default function Markdown({ children }: { children: string }) {
  return (
    <ReactMarkdown
      components={{
        a: ({ href = '', children: text }) => (href.startsWith('/') ? <Link href={href}>{text}</Link> : <a href={href} rel="noopener noreferrer">{text}</a>),
      }}
    >
      {children}
    </ReactMarkdown>
  );
}
