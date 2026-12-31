'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import JobStatus from '@/components/JobStatus';
import PartyPicker from '@/components/PartyPicker';
import RecentJobs from '@/components/RecentJobs';
import TemplatePicker from '@/components/TemplatePicker';
import UploadBox from '@/components/UploadBox';
import { useConfig } from '@/lib/configContext';
import { setCurrentJob } from '@/lib/currentJob';
import { PLAN_KEY } from '@/lib/usePlan';

export default function Workspace() {
  const limits = useConfig()?.limits; // the layout renders this page only once config has loaded
  const queryClient = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const [partyId, setPartyId] = useState(''); // '' = no party; kept between uploads in this visit
  const [templateId, setTemplateId] = useState(''); // '' = None; a template fits one party, so it resets with the party

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Upload</h1>
          <p>One file at a time. PDF, JPG, PNG, TIFF or Word (.docx){limits ? `, up to ${limits.maxFileMb} MB and ${limits.maxPages} pages` : ''}.</p>
        </div>
      </div>
      <div className="up-grid">
        <section className="card pick" aria-labelledby="pick-h">
          <div className="card-header">
            <div>
              <h2 className="card-title" id="pick-h">Job details</h2>
              <p className="card-description">Both are optional.</p>
            </div>
          </div>
          <div className="card-content stack">
            <PartyPicker value={partyId} onChange={(id) => { setPartyId(id); setTemplateId(''); }} />
            <TemplatePicker partyId={partyId} value={templateId} onChange={setTemplateId} />
          </div>
        </section>
        <div className="up-main">
          {limits && (
            <UploadBox
              limits={limits}
              partyId={partyId || undefined}
              templateId={templateId || undefined}
              onStarted={(job) => {
                setJobId(job.id);
                setCurrentJob(job.id);
                void queryClient.invalidateQueries({ queryKey: ['jobs'] });
                void queryClient.invalidateQueries({ queryKey: PLAN_KEY }); // the upload may already count against the plan
              }}
            />
          )}
          {jobId && <JobStatus key={jobId} jobId={jobId} />}
        </div>
      </div>
      <h2 className="section-title">Recent jobs</h2>
      <RecentJobs />
    </>
  );
}
