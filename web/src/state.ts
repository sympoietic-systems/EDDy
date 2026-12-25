import type {
  ArchiveEvent,
  AudioCue,
  ComparisonClassification,
  ComparisonResult,
  WorkEdition,
} from "./types";

const VISIT_KEY_PREFIX = "eddy.last_seen_seq.";

export function formatElapsed(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const h = Math.floor(safe / 3600);
  const m = Math.floor((safe % 3600) / 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

export function computeDatumPosition(elapsedSeconds: number, durationSeconds: number): number {
  if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) return 0;
  return Math.max(0, Math.min(1, elapsedSeconds / durationSeconds));
}

export function getSavedVisitSeq(runId: string): number {
  try {
    const raw = window.localStorage.getItem(VISIT_KEY_PREFIX + runId);
    if (!raw) return 0;
    const parsed = Number.parseInt(raw, 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
  } catch {
    return 0;
  }
}

export function saveVisitSeq(runId: string, seq: number): void {
  try {
    window.localStorage.setItem(VISIT_KEY_PREFIX + runId, String(Math.max(0, Math.floor(seq))));
  } catch {
    // Ignore storage unavailability (private browsing, etc.)
  }
}

export function filterEventsSinceVisit(events: ArchiveEvent[], savedSeq: number): ArchiveEvent[] {
  return events.filter((ev) => ev.seq > savedSeq);
}

export function formatClassificationLabel(cls: ComparisonClassification): string {
  switch (cls) {
    case "recorded_inheritance":
      return "Recorded inheritance";
    case "shared_template_convergence":
      return "Shared template convergence (no exchange)";
    case "claimed_unverified":
      return "Claimed (unverified)";
    case "independent":
      return "Independent";
  }
}

export function deriveFallbackCues(edition: WorkEdition): AudioCue[] {
  if (!edition.marks) return [];
  const width = Math.max(edition.marks.width || 800, 1);
  const bands: Array<[number, number]> = [];
  for (const op of edition.marks.operations) {
    if (op.kind === "band_remove" || op.kind === "gap" || op.kind === "cut") {
      const x0 = Number(op.params.x0 ?? 0);
      const x1 = Number(op.params.x1 ?? x0);
      if (x1 > x0) bands.push([x0, x1]);
    }
  }
  bands.sort((a, b) => a[0] - b[0]);

  const cues: AudioCue[] = [];
  let cursor = 0;
  let idx = 0;
  for (const [bx0, bx1] of bands) {
    const sx0 = Math.max(0, Math.min(1, bx0 / width));
    const sx1 = Math.max(sx0, Math.min(1, bx1 / width));
    if (sx0 > cursor) {
      idx += 1;
      cues.push({
        cue_id: `local-${idx}`,
        op_id: "field_lines",
        kind: "friction_stroke",
        start_t: cursor,
        end_t: sx0,
        x_start: cursor * width,
        x_end: bx0,
        transfer_confirmed: false,
        source_edition_id: null,
        envelope_id: null,
        label: "dry stroke",
      });
    }
    idx += 1;
    cues.push({
      cue_id: `local-${idx}`,
      op_id: "void_band",
      kind: "interruption_gap",
      start_t: sx0,
      end_t: sx1,
      x_start: bx0,
      x_end: bx1,
      transfer_confirmed: false,
      source_edition_id: null,
      envelope_id: null,
      label: "interruption gap",
    });
    cursor = sx1;
  }
  if (cursor < 1) {
    idx += 1;
    cues.push({
      cue_id: `local-${idx}`,
      op_id: "field_lines",
      kind: "friction_stroke",
      start_t: cursor,
      end_t: 1,
      x_start: cursor * width,
      x_end: width,
      transfer_confirmed: false,
      source_edition_id: null,
      envelope_id: null,
      label: "dry stroke resume",
    });
  }
  return cues;
}

export function buildListeningAnnouncement(
  edition: WorkEdition,
  comparison?: ComparisonResult | null,
): string {
  if (!comparison) {
    return `Listening to ${edition.title} (${edition.resident_id}, edition v${edition.version}). Reading recorded strokes and interruptions.`;
  }
  const hasTransfer = comparison.audio_cues.some((c) => c.transfer_confirmed);
  if (hasTransfer && comparison.classification === "recorded_inheritance") {
    const envs = comparison.verified_envelope_ids.join(", ");
    return (
      `Comparing ${comparison.right_title} against ${comparison.left_title}. ` +
      `Recorded inheritance verified${envs ? ` via ${envs}` : ""}. ` +
      `Secondary surface contact marks the inherited interruption.`
    );
  }
  if (comparison.classification === "shared_template_convergence") {
    return (
      `Comparing ${comparison.right_title} against ${comparison.left_title}. ` +
      `Shared template convergence with no recorded exchange. No transfer marker will sound.`
    );
  }
  return (
    `Comparing ${comparison.right_title} against ${comparison.left_title}. ` +
    `${formatClassificationLabel(comparison.classification)}.`
  );
}
