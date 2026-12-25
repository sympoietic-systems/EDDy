import { describe, expect, it } from "vitest";

import { scheduleCueTimeline } from "../audio/engine";
import {
  buildListeningAnnouncement,
  computeDatumPosition,
  filterEventsSinceVisit,
  formatElapsed,
} from "../state";
import type { ArchiveEvent, AudioCue, ComparisonResult, WorkEdition } from "../types";

const sampleEdition: WorkEdition = {
  edition_id: "ed-interval-1",
  work_id: "work-interval",
  run_id: "rehearsal-erased-line-01",
  resident_id: "printmaker",
  title: "Interval",
  medium: "structured_marks",
  version: 1,
  created_at: "2026-12-24T19:15:00Z",
  released_public: true,
  text_body: null,
  marks: null,
  parent_edition_ids: ["ed-margin-1"],
  template_id: "sheet-open-v2",
  public_note: "Relocated 60px gap.",
  content_hash: "abc",
};

describe("state helpers", () => {
  it("formats elapsed seconds as HH:MM", () => {
    expect(formatElapsed(0)).toBe("00:00");
    expect(formatElapsed(18 * 60)).toBe("00:18");
    expect(formatElapsed(615 * 60)).toBe("10:15");
    expect(formatElapsed(86400)).toBe("24:00");
  });

  it("clamps datum position to [0, 1]", () => {
    expect(computeDatumPosition(-50, 1000)).toBe(0);
    expect(computeDatumPosition(250, 1000)).toBe(0.25);
    expect(computeDatumPosition(1500, 1000)).toBe(1);
    expect(computeDatumPosition(100, 0)).toBe(0);
  });

  it("filters events strictly after the saved local visit seq", () => {
    const events: ArchiveEvent[] = [
      {
        seq: 1,
        event_id: "e1",
        action_id: "a1",
        run_id: "r",
        timestamp: "2026-12-25T00:00:00Z",
        elapsed_seconds: 0,
        event_type: "cohort_formed",
        actor_id: null,
        visibility: "public",
        summary: "Formed",
        payload: {},
      },
      {
        seq: 3,
        event_id: "e3",
        action_id: "a3",
        run_id: "r",
        timestamp: "2026-12-25T00:18:00Z",
        elapsed_seconds: 1080,
        event_type: "work_released",
        actor_id: "printmaker",
        visibility: "public",
        summary: "Margin",
        payload: {},
      },
    ];
    expect(filterEventsSinceVisit(events, 1).map((e) => e.seq)).toEqual([3]);
    expect(filterEventsSinceVisit(events, 3)).toEqual([]);
  });
});

describe("tactile audio cue scheduler", () => {
  it("never emits transfer_contact when transfer_confirmed is false", () => {
    const cues: AudioCue[] = [
      {
        cue_id: "c1",
        op_id: "field_lines",
        kind: "friction_stroke",
        start_t: 0,
        end_t: 0.425,
        x_start: 0,
        x_end: 340,
        transfer_confirmed: false,
        source_edition_id: null,
        envelope_id: null,
        label: "dry stroke",
      },
      {
        cue_id: "c2",
        op_id: "void_band",
        kind: "interruption_gap",
        start_t: 0.425,
        end_t: 0.5,
        x_start: 340,
        x_end: 400,
        transfer_confirmed: false,
        source_edition_id: null,
        envelope_id: null,
        label: "interruption gap",
      },
    ];
    const timeline = scheduleCueTimeline(cues, 4.0);
    expect(timeline.some((e) => e.kind === "transfer_contact")).toBe(false);
    expect(timeline.some((e) => e.kind === "gap_silence")).toBe(true);

    const conv: ComparisonResult = {
      left_edition_id: "ed-margin-1",
      right_edition_id: "ed-fold-1",
      left_title: "Margin",
      right_title: "Fold",
      classification: "shared_template_convergence",
      explanation: "Shared template with no exchange.",
      shared_template_id: "sheet-a4-margin-v1",
      band_position_match: true,
      band_width_match: true,
      matched_bands: [],
      verified_envelope_ids: [],
      unverified_claims: [],
      audio_cues: cues,
    };
    expect(buildListeningAnnouncement(sampleEdition, conv)).toContain("No transfer marker");
  });

  it("emits transfer_contact only at confirmed inheritance gap boundaries", () => {
    const cues: AudioCue[] = [
      {
        cue_id: "c1",
        op_id: "field_lines",
        kind: "friction_stroke",
        start_t: 0,
        end_t: 0.6,
        x_start: 0,
        x_end: 480,
        transfer_confirmed: false,
        source_edition_id: null,
        envelope_id: null,
        label: "dry stroke",
      },
      {
        cue_id: "c2",
        op_id: "void_band",
        kind: "interruption_gap",
        start_t: 0.6,
        end_t: 0.7,
        x_start: 480,
        x_end: 560,
        transfer_confirmed: true,
        source_edition_id: "ed-margin-1",
        envelope_id: "env-critic-challenge",
        label: "inherited interruption",
      },
    ];
    const timeline = scheduleCueTimeline(cues, 5.0);
    const transfers = timeline.filter((e) => e.kind === "transfer_contact");
    expect(transfers).toHaveLength(1);
    expect(transfers[0].startSec).toBeCloseTo(3.0, 2);
    expect(transfers[0].label).toContain("env-critic-challenge");

    const inh: ComparisonResult = {
      left_edition_id: "ed-margin-1",
      right_edition_id: "ed-interval-1",
      left_title: "Margin",
      right_title: "Interval",
      classification: "recorded_inheritance",
      explanation: "Verified inheritance.",
      shared_template_id: null,
      band_position_match: false,
      band_width_match: true,
      matched_bands: [],
      verified_envelope_ids: ["env-critic-challenge"],
      unverified_claims: [],
      audio_cues: cues,
    };
    expect(buildListeningAnnouncement(sampleEdition, inh)).toContain("env-critic-challenge");
  });
});
