export type PreviewKind = 'pdf' | 'image' | 'grid' | 'text' | 'none';

const KINDS: Record<string, PreviewKind> = {
  pdf: 'pdf',
  jpg: 'image', jpeg: 'image', png: 'image',
  xlsx: 'grid', csv: 'grid',
  md: 'text', txt: 'text',
};

/** Case-insensitive extension map. Anything unknown (or no extension) is download-only. */
export function previewKind(filename: string): PreviewKind {
  const dot = filename.lastIndexOf('.');
  const ext = filename.slice(dot + 1).toLowerCase();
  return dot > 0 && Object.hasOwn(KINDS, ext) ? KINDS[ext] : 'none';
}
