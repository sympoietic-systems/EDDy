/**
 * Strictly read-only client for the EDDY Exhibition API.
 * Never sends viewer selections, reading time, or audio telemetry back to the server.
 */

import type {
  ArchiveEvent,
  ComparisonResult,
  Envelope,
  PublicSnapshot,
  ResidentTrail,
  RunRecord,
} from "./types";

async function getJson<T>(url: string): Promise<T> {
  const resp = await fetch(url, { method: "GET" });
  if (!resp.ok) {
    throw new Error(`Request failed (${resp.status}): ${url}`);
  }
  return (await resp.json()) as T;
}

export async function fetchRuns(): Promise<RunRecord[]> {
  const data = await getJson<{ runs: RunRecord[] }>("/api/runs");
  return data.runs;
}

export async function fetchSnapshot(runId: string): Promise<PublicSnapshot> {
  return getJson<PublicSnapshot>(`/api/runs/${encodeURIComponent(runId)}/snapshot`);
}

export async function fetchCompare(
  runId: string,
  leftEditionId: string,
  rightEditionId: string,
): Promise<ComparisonResult> {
  const qs = new URLSearchParams({ left: leftEditionId, right: rightEditionId });
  return getJson<ComparisonResult>(`/api/runs/${encodeURIComponent(runId)}/compare?${qs}`);
}

export async function fetchResidentTrail(
  runId: string,
  residentId: string,
): Promise<ResidentTrail> {
  return getJson<ResidentTrail>(
    `/api/runs/${encodeURIComponent(runId)}/residents/${encodeURIComponent(residentId)}/trail`,
  );
}

export async function fetchExchange(runId: string, envelopeId: string): Promise<Envelope> {
  return getJson<Envelope>(
    `/api/runs/${encodeURIComponent(runId)}/exchanges/${encodeURIComponent(envelopeId)}`,
  );
}

export function buildSvgUrl(
  runId: string,
  workId: string,
  editionId: string,
  compareWith?: string | null,
): string {
  const base =
    `/api/runs/${encodeURIComponent(runId)}/works/${encodeURIComponent(workId)}` +
    `/editions/${encodeURIComponent(editionId)}/svg`;
  if (!compareWith) return base;
  const qs = new URLSearchParams({ compare_with: compareWith });
  return `${base}?${qs}`;
}

export type StreamConnectionState = "open" | "closed" | "error";

export function openEventStream(
  runId: string,
  afterSeq: number,
  onEvent: (event: ArchiveEvent) => void,
  onStatusChange?: (state: StreamConnectionState) => void,
): EventSource {
  const qs = new URLSearchParams({ after_seq: String(Math.max(0, afterSeq)) });
  const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/stream?${qs}`);

  es.addEventListener("open", () => onStatusChange?.("open"));
  es.addEventListener("error", () => {
    onStatusChange?.(es.readyState === EventSource.CLOSED ? "closed" : "error");
  });
  es.addEventListener("archive_event", (msg) => {
    try {
      const parsed = JSON.parse((msg as MessageEvent).data) as ArchiveEvent;
      onEvent(parsed);
    } catch {
      // Ignore malformed SSE payloads cleanly
    }
  });
  return es;
}
