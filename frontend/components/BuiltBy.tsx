import { AUTHOR_EMAIL, LINKEDIN_URL } from '@/lib/site';

const EXTERNAL = { target: '_blank', rel: 'noopener noreferrer' } as const;

/** The footer's credit line: "Built by rdodiya", then LinkedIn (only once lib/site.ts has the address) and Email. */
export default function BuiltBy({ linkedin = LINKEDIN_URL }: { linkedin?: string }) {
  return (
    <p className="foot-made">
      Built by rdodiya
      {linkedin && <> <span aria-hidden="true">·</span> <a href={linkedin} {...EXTERNAL}>LinkedIn</a></>}
      {' '}<span aria-hidden="true">·</span> <a href={`mailto:${AUTHOR_EMAIL}`} {...EXTERNAL}>Email</a>
    </p>
  );
}
