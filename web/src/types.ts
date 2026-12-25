export type RunStatus = "pending" | "live" | "delayed" | "replay" | "closed";
export type MediumType = "text" | "structured_marks" | "p5_source";
export type EnvelopeState =
  | "queued"
  | "delivered"
  | "selected_for_context"
  | "inspected"
  | "cited"
  | "transformed"
  | "declined"
  | "expired"
  | "failed";
export type ComparisonClassification =
  | "recorded_inheritance"
  | "claimed_unverified"
  | "shared_template_convergence"
  | "independent";
export type AudioCueKind = "friction_stroke" | "interruption_gap" | "detour_arc";

export interface RunRecord {
  run_id: string;
  question: string;
  duration_seconds: number;
  status: RunStatus;
  started_at: string;
  ended_at: string | null;
  terminal_reason: string | null;
  llm_mode: string;
  model_id: string;
  notes: string;
}

export interface ResidentProfile {
  resident_id: string;
  name: string;
  practice: string;
  disposition_summary: string;
  provisional_assumption: string;
  material_scope: string;
  status: string;
}

export interface CohortProposal {
  question: string;
  duration_seconds: number;
  rationale: string;
  blind_spot: string;
  model_id: string;
  residents: ResidentProfile[];
}

export interface Work {
  work_id: string;
  run_id: string;
  resident_id: string;
  title: string;
  medium: MediumType;
  created_at: string;
  released_public: boolean;
}

export interface MarkOperation {
  op_id: string;
  kind: string;
  params: Record<string, unknown>;
  derived_from?: {
    parent_work_id?: string | null;
    parent_edition_id?: string | null;
    parent_op_id?: string | null;
    envelope_id?: string | null;
    channel?: string;
    note?: string;
  } | null;
}

export interface MarkDocument {
  width: number;
  height: number;
  template_id: string | null;
  margin_band: [number, number] | null;
  operations: MarkOperation[];
}

export interface WorkEdition {
  edition_id: string;
  work_id: string;
  run_id: string;
  resident_id: string;
  title: string;
  medium: MediumType;
  version: number;
  created_at: string;
  released_public: boolean;
  text_body: string | null;
  marks: MarkDocument | null;
  parent_edition_ids: string[];
  template_id: string | null;
  public_note: string;
  content_hash: string;
}

export interface EnvelopeTransition {
  state: EnvelopeState;
  timestamp: string;
  note: string;
}

export interface Envelope {
  envelope_id: string;
  run_id: string;
  sender_id: string;
  recipient_id: string;
  envelope_type: string;
  current_state: EnvelopeState;
  created_at: string;
  expires_at: string | null;
  statement: string;
  work_edition_id: string | null;
  reply_to_envelope_id: string | null;
  relay_permitted: boolean;
  visibility: "public" | "operator";
  transitions: EnvelopeTransition[];
}

export interface ArchiveEvent {
  seq: number;
  event_id: string;
  action_id: string;
  run_id: string;
  timestamp: string;
  elapsed_seconds: number;
  event_type: string;
  actor_id: string | null;
  visibility: "public" | "operator";
  summary: string;
  payload: Record<string, unknown>;
}

export interface ExclusionNote {
  exclusion_id: string;
  run_id: string;
  source_edition_id: string | null;
  omitted_work_id: string | null;
  omitted_edition_id: string | null;
  actor_id: string | null;
  timestamp: string;
  reason: string;
  visibility: "public" | "operator";
}

export interface ProviderSwitch {
  switch_id: string;
  run_id: string;
  scope: string;
  old_provider: string | null;
  new_provider: string;
  effective_at: string;
  reason: string;
}

export interface PublicSnapshot {
  run: RunRecord;
  cohort: CohortProposal | null;
  works: Work[];
  editions: WorkEdition[];
  envelopes: Envelope[];
  events: ArchiveEvent[];
  exclusions_noted: ExclusionNote[];
  provider_switches?: ProviderSwitch[];
  last_seq: number;
}

export interface AudioCue {
  cue_id: string;
  op_id: string;
  kind: AudioCueKind;
  start_t: number;
  end_t: number;
  x_start: number | null;
  x_end: number | null;
  transfer_confirmed: boolean;
  source_edition_id: string | null;
  envelope_id: string | null;
  label: string;
}

export interface VoidBandMatch {
  left_band: [number, number];
  right_band: [number, number];
  left_width: number;
  right_width: number;
  exact_position_match: boolean;
  width_match: boolean;
}

export interface ComparisonResult {
  left_edition_id: string;
  right_edition_id: string;
  left_title: string;
  right_title: string;
  classification: ComparisonClassification;
  explanation: string;
  shared_template_id: string | null;
  band_position_match: boolean;
  band_width_match: boolean;
  matched_bands: VoidBandMatch[];
  verified_envelope_ids: string[];
  unverified_claims: Array<Record<string, unknown>>;
  audio_cues: AudioCue[];
}

export interface ResidentTrail {
  resident: ResidentProfile;
  events: ArchiveEvent[];
  editions: WorkEdition[];
  envelopes: Envelope[];
}
