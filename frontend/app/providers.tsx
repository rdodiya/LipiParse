'use client';

import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { createContext, useContext, useState, type ReactNode } from 'react';
import ServiceDown from '@/components/ServiceDown';
import { loadConfig, type AppConfig } from '@/lib/config';

const ConfigContext = createContext<AppConfig | undefined>(undefined);

/** The runtime config, or undefined while it is still loading. */
export const useConfig = () => useContext(ConfigContext);

function ConfigProvider({ children }: { children: ReactNode }) {
  const { data, isError, refetch } = useQuery({
    queryKey: ['config'],
    queryFn: () => loadConfig(process.env.NEXT_PUBLIC_BASE_PATH ?? ''),
    retry: false, // the screen below has a Retry button
    staleTime: Infinity,
  });
  if (isError) return <ServiceDown onRetry={() => void refetch()} />;
  return <ConfigContext.Provider value={data}>{children}</ConfigContext.Provider>;
}

export default function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={client}>
      <ConfigProvider>{children}</ConfigProvider>
    </QueryClientProvider>
  );
}
