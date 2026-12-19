'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import JobStatus from '@/components/JobStatus';
import PartyPicker from '@/components/PartyPicker';
import RecentJobs from '@/components/RecentJobs';
import UploadBox from '@/components/UploadBox';
import { useConfig } from '@/lib/configContext';
import { setCurrentJob } from '@/lib/currentJob';

export default function Workspace() {
  const limits = useConfig()?.limits; // the layout renders this page only once config has loaded
  const queryClient = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const [partyId, setPartyId] = useState(''); // '' = no party; kept between uploads in this visit

  return (
    <>
      <h1 className="view-title">Upload</h1>
      <div className="up-wall">
        <PartyPicker value={partyId} onChange={setPartyId} />
        {limits && (
          <UploadBox
            limits={limits}
            partyId={partyId || undefined}
            onStarted={(job) => {
              setJobId(job.id);
              setCurrentJob(job.id);
              void queryClient.invalidateQueries({ queryKey: ['jobs'] });
            }}
          />
        )}
        {jobId && <JobStatus key={jobId} jobId={jobId} />}
      </div>
      <h2 className="sub">Recent jobs</h2>
      <RecentJobs />
    </>
  );
}
