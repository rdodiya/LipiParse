import { describe, expect, it } from 'vitest';
import { safeNext } from '@/lib/auth';

describe('safeNext', () => {
  it('keeps in-app workspace paths, query and hash', () => {
    expect(safeNext('/workspace')).toBe('/workspace');
    expect(safeNext('/workspace/')).toBe('/workspace/');
    expect(safeNext('/workspace/job?id=1#x')).toBe('/workspace/job?id=1#x');
    expect(safeNext('/workspace?tab=2')).toBe('/workspace?tab=2');
  });

  it('refuses empty, missing and other paths', () => {
    expect(safeNext(null)).toBeNull();
    expect(safeNext(undefined)).toBeNull();
    expect(safeNext('')).toBeNull();
    expect(safeNext('/login')).toBeNull();
    expect(safeNext('/workspaces')).toBeNull();
    expect(safeNext('https://evil.example/workspace')).toBeNull();
    expect(safeNext('//evil.example/workspace')).toBeNull();
  });

  it('refuses dot segments that leave /workspace or reach another host', () => {
    expect(safeNext('/workspace/../login')).toBeNull();
    expect(safeNext('/workspace/..//evil.example')).toBeNull();
    expect(safeNext('/workspace/%2e%2e//evil.example')).toBeNull();
    expect(safeNext('/workspace/.%2e//evil.example')).toBeNull();
    expect(safeNext('/workspace/../../evil.example')).toBeNull();
  });

  it('refuses backslashes, control characters and line breaks', () => {
    expect(safeNext('/workspace\\..\\evil')).toBeNull();
    expect(safeNext('/workspace/\\evil.example')).toBeNull();
    expect(safeNext('/workspace/\nx')).toBeNull();
    expect(safeNext('/workspace/\tx')).toBeNull();
  });
});
