import Icon, { type IconName } from '@/components/Icon';

// The landing's "Where your files live" strip: what happens to a file, in four steps. Static, no script, no motion.
// It speaks only about what the service stores: the original and the data read from it (rows, the text around the
// table, edit history, search text) are stored encrypted; a job is deleted after 30 days or at once from History.

const STEPS: { title: string; icon: IconName; text: string }[] = [
  { title: 'Upload', icon: 'upload', text: 'A PDF, a scan, a phone photo or a Word file.' },
  { title: 'Stored encrypted', icon: 'lock', text: 'The file, its rows, the text around the table, your edits and the search text.' },
  { title: 'Reviewed by you', icon: 'eye', text: 'Compare, fix any cell, then export.' },
  { title: 'Deleted', icon: 'trash', text: 'Files and results are deleted after 30 days, or at once from History.' },
];

export default function FileJourney() {
  return (
    <ol className="vault" aria-label="What happens to a file">
      {STEPS.map((s, i) => (
        <li key={s.title} className={i === 1 ? 'is-lock' : undefined}>
          <span className="vault-ic" aria-hidden="true"><Icon name={s.icon} /></span>
          <div className="vault-t"><h3>{s.title}</h3><p>{s.text}</p></div>
        </li>
      ))}
    </ol>
  );
}
