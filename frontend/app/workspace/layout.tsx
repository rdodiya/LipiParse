import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import WorkspaceShell from '@/components/WorkspaceShell';

// Behind sign-in and nothing for a search engine to read; on a project path robots.txt is ignored, so noindex is the real guard.
export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Your LipiParse workspace: upload documents, review the extracted rows beside the original and export.',
  robots: { index: false, follow: false },
};

export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  return <WorkspaceShell>{children}</WorkspaceShell>;
}
