'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import JobStatus from '@/components/JobStatus';
import RecentJobs from '@/components/RecentJobs';
import UploadBox from '@/components/UploadBox';
import { useConfig } from '@/lib/configContext';
import { setCurrentJob } from '@/lib/currentJob';

export default function Workspace() {
  const limits = useConfig()?.limits; // the layout renders this page only once config has loaded
  const queryClient = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);

  return (
    <>
      <h1 className="view-title">Upload</h1>
      <div className="up-wall">
        {limits && (
          <UploadBox
            limits={limits}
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
