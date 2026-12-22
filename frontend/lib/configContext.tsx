'use client';

import { useQuery } from '@tanstack/react-query';
import { createContext, useContext, type ReactNode } from 'react';
import ServiceDown from '@/components/ServiceDown';
import { loadConfig, type AppConfig } from '@/lib/config';

interface ConfigState {
  config: AppConfig | undefined;
  isError: boolean;
  retry: () => void;
}
const ConfigContext = createContext<ConfigState>({ config: undefined, isError: false, retry: () => {} });

/** The runtime config, or undefined while it is loading (or failed). */
export const useConfig = () => useContext(ConfigContext).config;

/** Loads the config once for the whole app. It never blocks a page: use <RequireConfig> where config is needed. */
export function ConfigProvider({ children }: { children: ReactNode }) {
  const { data, isError, refetch } = useQuery({
    queryKey: ['config'],
    queryFn: () => loadConfig(process.env.NEXT_PUBLIC_BASE_PATH ?? ''),
    retry: false, // <ServiceDown> has a Retry button
    staleTime: Infinity,
  });
  return (
    <ConfigContext.Provider value={{ config: data, isError, retry: () => void refetch() }}>
      {children}
    </ConfigContext.Provider>
  );
}

/** Renders children once config is loaded; the service-unreachable screen if it failed. Public pages do not use it. */
export function RequireConfig({ children }: { children: ReactNode }) {
  const { config, isError, retry } = useContext(ConfigContext);
  if (isError) return <ServiceDown onRetry={retry} />;
  if (!config) return <p className="loading" role="status">Loading</p>;
  return <>{children}</>;
}
