import "./styles.css";

import {
  buildSvgUrl,
  fetchCompare,
  fetchExchange,
  fetchResidentTrail,
  fetchRuns,
  fetchSnapshot,
  openEventStream,
  type StreamConnectionState,
} from "./api";
import { TactileAudioEngine } from "./audio/engine";
import {
  buildListeningAnnouncement,
  computeDatumPosition,
  deriveFallbackCues,
  filterEventsSinceVisit,
  formatClassificationLabel,
  formatElapsed,
  getSavedVisitSeq,
  saveVisitSeq,
} from "./state";
import type {
  ArchiveEvent,
  ComparisonResult,
  Envelope,
  PublicSnapshot,
  ResidentTrail,
  RunRecord,
  WorkEdition,
} from "./types";

type MarginTab = "compare" | "follow" | "exchange" | "why";

interface AppState {
  runs: RunRecord[];
  selectedRunId: string | null;
  snapshot: PublicSnapshot | null;
  selectedEditionId: string | null;
  compareWithEditionId: string | null;
  compareViewMode: "overlay" | "side";
  comparison: ComparisonResult | null;
  activeTab: MarginTab;
  selectedResidentId: string | null;
  residentTrail: ResidentTrail | null;
  selectedEnvelopeId: string | null;
  selectedEnvelope: Envelope | null;
  savedVisitSeq: number;
  showSinceVisit: boolean;
  viewPaused: boolean;
  bufferedEvents: ArchiveEvent[];
  streamState: StreamConnectionState;
  playheadT: number | null;
  error: string | null;
  announcement: string;
}

const audio = new TactileAudioEngine();
let activeStream: EventSource | null = null;
const prefersReducedMotion =
  typeof window !== "undefined" &&
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

const state: AppState = {
  runs: [],
  selectedRunId: null,
  snapshot: null,
  selectedEditionId: null,
  compareWithEditionId: null,
  compareViewMode: prefersReducedMotion ? "side" : "overlay",
  comparison: null,
  activeTab: "compare",
  selectedResidentId: null,
  residentTrail: null,
  selectedEnvelopeId: null,
  selectedEnvelope: null,
  savedVisitSeq: 0,
  showSinceVisit: false,
  viewPaused: false,
  bufferedEvents: [],
  streamState: "closed",
  playheadT: null,
  error: null,
  announcement: "",
};

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getSelectedEdition(): WorkEdition | null {
  if (!state.snapshot || !state.selectedEditionId) return null;
  return state.snapshot.editions.find((e) => e.edition_id === state.selectedEditionId) ?? null;
}

function getEditionById(id: string | null): WorkEdition | null {
  if (!state.snapshot || !id) return null;
  return state.snapshot.editions.find((e) => e.edition_id === id) ?? null;
}

function announce(text: string): void {
  state.announcement = text;
  const region = document.getElementById("live-region");
  if (region) region.textContent = text;
}

function closeStream(): void {
  if (activeStream) {
    activeStream.close();
    activeStream = null;
  }
}

async function loadRun(runId: string): Promise<void> {
  closeStream();
  audio.stop();
  state.error = null;
  state.selectedRunId = runId;
  state.bufferedEvents = [];
  state.viewPaused = false;
  state.showSinceVisit = false;
  state.playheadT = null;

  try {
    const snap = await fetchSnapshot(runId);
    state.snapshot = snap;
    state.savedVisitSeq = getSavedVisitSeq(runId);

    const marksEditions = snap.editions.filter((e) => e.medium === "structured_marks");
    const preferred =
      snap.editions.find((e) => e.edition_id === "ed-interval-1") ??
      marksEditions[marksEditions.length - 1] ??
      snap.editions[0] ??
      null;
    state.selectedEditionId = preferred?.edition_id ?? null;

    const defaultLeft =
      preferred?.parent_edition_ids?.[0] ??
      (preferred && marksEditions.find((e) => e.edition_id !== preferred.edition_id)?.edition_id) ??
      null;
    state.compareWithEditionId = defaultLeft;
    state.comparison = null;

    state.selectedResidentId = snap.cohort?.residents[0]?.resident_id ?? null;
    state.residentTrail = null;
    state.selectedEnvelopeId = snap.envelopes[0]?.envelope_id ?? null;
    state.selectedEnvelope = null;

    if (state.selectedEditionId && state.compareWithEditionId) {
      await refreshComparison();
    }
    if (state.selectedResidentId) {
      state.residentTrail = await fetchResidentTrail(runId, state.selectedResidentId);
    }
    if (state.selectedEnvelopeId) {
      state.selectedEnvelope = await fetchExchange(runId, state.selectedEnvelopeId);
    }

    if (snap.run.status === "live" || snap.run.status === "delayed") {
      activeStream = openEventStream(
        runId,
        snap.last_seq,
        (ev) => handleIncomingEvent(ev),
        (conn) => {
          state.streamState = conn;
          render();
        },
      );
    } else {
      state.streamState = "closed";
    }
    announce(`Loaded residency ${snap.run.run_id}. Status: ${snap.run.status}.`);
  } catch (err) {
    state.error = err instanceof Error ? err.message : String(err);
  }
  render();
}

function handleIncomingEvent(ev: ArchiveEvent): void {
  if (!state.snapshot) return;
  if (state.snapshot.events.some((existing) => existing.seq === ev.seq)) return;

  if (state.viewPaused) {
    state.bufferedEvents.push(ev);
    render();
    return;
  }
  state.snapshot.events.push(ev);
  state.snapshot.last_seq = Math.max(state.snapshot.last_seq, ev.seq);
  announce(`New archive event: ${ev.summary}`);
  // Refresh snapshot for work/envelope updates without sending viewer telemetry
  if (
    state.selectedRunId &&
    (ev.event_type === "work_released" ||
      ev.event_type === "envelope_sent" ||
      ev.event_type === "provider_switched" ||
      ev.event_type === "run_closed")
  ) {
    void fetchSnapshot(state.selectedRunId).then((fresh) => {
      state.snapshot = fresh;
      render();
    });
  } else {
    render();
  }
}

async function refreshComparison(): Promise<void> {
  if (!state.selectedRunId || !state.selectedEditionId || !state.compareWithEditionId) {
    state.comparison = null;
    return;
  }
  if (state.selectedEditionId === state.compareWithEditionId) {
    state.comparison = null;
    return;
  }
  try {
    state.comparison = await fetchCompare(
      state.selectedRunId,
      state.compareWithEditionId,
      state.selectedEditionId,
    );
  } catch {
    state.comparison = null;
  }
}

async function selectEdition(editionId: string, compareWith?: string | null): Promise<void> {
  audio.stop();
  state.playheadT = null;
  state.selectedEditionId = editionId;
  if (compareWith !== undefined) {
    state.compareWithEditionId = compareWith;
  } else if (state.compareWithEditionId === editionId) {
    state.compareWithEditionId = null;
  }
  await refreshComparison();
  const ed = getSelectedEdition();
  if (ed) announce(`Selected edition ${ed.title} (${ed.resident_id}).`);
  render();
}

async function selectResident(residentId: string): Promise<void> {
  if (!state.selectedRunId) return;
  state.selectedResidentId = residentId;
  state.activeTab = "follow";
  try {
    state.residentTrail = await fetchResidentTrail(state.selectedRunId, residentId);
  } catch {
    state.residentTrail = null;
  }
  render();
}

async function selectEnvelope(envelopeId: string): Promise<void> {
  if (!state.selectedRunId) return;
  state.selectedEnvelopeId = envelopeId;
  state.activeTab = "exchange";
  try {
    state.selectedEnvelope = await fetchExchange(state.selectedRunId, envelopeId);
  } catch {
    state.selectedEnvelope = null;
  }
  render();
}

async function playSelectedWork(): Promise<void> {
  const ed = getSelectedEdition();
  if (!ed) return;
  const cues =
    state.comparison && state.comparison.audio_cues.length > 0
      ? state.comparison.audio_cues
      : deriveFallbackCues(ed);

  if (cues.length === 0) {
    announce(`${ed.title} is a text edition with no structured mark cues to play.`);
    return;
  }

  const msg = buildListeningAnnouncement(ed, state.comparison);
  announce(msg);

  const residentIdx = Math.max(
    0,
    state.snapshot?.cohort?.residents.findIndex((r) => r.resident_id === ed.resident_id) ?? 0,
  );

  await audio.playWorkCues(cues, {
    durationSec: 4.5,
    inquiryIndex: residentIdx,
    onProgress: (t) => {
      state.playheadT = t;
      const line = document.getElementById("playhead-line");
      if (line) {
        if (t === null) {
          line.style.display = "none";
        } else {
          line.style.display = "block";
          line.style.left = `${(t * 100).toFixed(2)}%`;
        }
      }
    },
  });
  render();
}

function renderStatusBadge(): string {
  if (!state.snapshot) {
    return `<span class="status-badge status-badge--muted"><span class="status-dot"></span>IDLE</span>`;
  }
  const st = state.snapshot.run.status;
  if (st === "live" && state.streamState === "error") {
    return `<span class="status-badge status-badge--muted"><span class="status-dot"></span>DELAYED</span>`;
  }
  const isMuted = st === "closed" || st === "replay";
  return `<span class="status-badge${isMuted ? " status-badge--muted" : ""}"><span class="status-dot"></span>${esc(st.toUpperCase())}</span>`;
}

function renderActiveWork(): string {
  const snap = state.snapshot;
  const ed = getSelectedEdition();
  if (!snap || !ed) {
    return `<div class="empty-state">Select a residency edition from the datum below to inspect it.</div>`;
  }

  const compareEd = getEditionById(state.compareWithEditionId);
  const omissionsTouching = snap.exclusions_noted.filter(
    (x) => x.source_edition_id === ed.edition_id || x.omitted_edition_id === ed.edition_id,
  );

  const compareOptions = snap.editions
    .filter((e) => e.edition_id !== ed.edition_id && e.medium === "structured_marks")
    .map(
      (e) =>
        `<option value="${esc(e.edition_id)}"${e.edition_id === state.compareWithEditionId ? " selected" : ""}>${esc(e.title)} (${esc(e.resident_id)})</option>`,
    )
    .join("");

  let sheetHtml = "";
  if (ed.medium === "structured_marks" && ed.marks) {
    if (state.compareViewMode === "side" && compareEd && compareEd.medium === "structured_marks") {
      const leftUrl = buildSvgUrl(snap.run.run_id, compareEd.work_id, compareEd.edition_id);
      const rightUrl = buildSvgUrl(snap.run.run_id, ed.work_id, ed.edition_id);
      sheetHtml = `
        <div class="sheet-side-by-side">
          <div>
            <img class="sheet-img" src="${esc(leftUrl)}" alt="${esc(compareEd.title)} structured marks" />
            <p class="sheet-caption">Reference: ${esc(compareEd.title)} (${esc(compareEd.resident_id)})</p>
          </div>
          <div class="sheet-overlay-wrap">
            <img class="sheet-img" src="${esc(rightUrl)}" alt="${esc(ed.title)} structured marks" />
            <div id="playhead-line" class="playhead-line" style="display:${state.playheadT !== null ? "block" : "none"};left:${((state.playheadT ?? 0) * 100).toFixed(2)}%"></div>
            <p class="sheet-caption">Active: ${esc(ed.title)} (${esc(ed.resident_id)})</p>
          </div>
        </div>
      `;
    } else {
      const svgUrl = buildSvgUrl(
        snap.run.run_id,
        ed.work_id,
        ed.edition_id,
        state.compareWithEditionId,
      );
      sheetHtml = `
        <div class="sheet-overlay-wrap">
          <img class="sheet-img" src="${esc(svgUrl)}" alt="${esc(ed.title)} structured marks${compareEd ? ` overlaid with ${esc(compareEd.title)}` : ""}" />
          <div id="playhead-line" class="playhead-line" style="display:${state.playheadT !== null ? "block" : "none"};left:${((state.playheadT ?? 0) * 100).toFixed(2)}%"></div>
        </div>
      `;
    }
  } else {
    sheetHtml = `
      <article class="text-sheet">
        <p>${esc(ed.text_body ?? "No text body recorded.")}</p>
      </article>
    `;
  }

  const omissionHtml = omissionsTouching
    .map((x) => {
      const jumpBtn =
        x.omitted_edition_id && x.omitted_edition_id !== ed.edition_id
          ? `<button class="btn btn--small" data-action="select-edition" data-edition="${esc(x.omitted_edition_id)}">Inspect omitted edition (${esc(x.omitted_edition_id)})</button>`
          : "";
      return `
        <div class="callout">
          <span class="callout-label">Excluded / Omission Record</span>
          <p class="card-text">${esc(x.reason)}</p>
          ${jumpBtn ? `<div>${jumpBtn}</div>` : ""}
        </div>
      `;
    })
    .join("");

  return `
    <div class="work-header">
      <div>
        <h2 class="work-title">${esc(ed.title)} <span class="work-meta">v${ed.version}</span></h2>
        <div class="work-meta">${esc(ed.resident_id)} · ${esc(ed.medium)}${ed.template_id ? ` · template ${esc(ed.template_id)}` : ""}</div>
      </div>
      <div class="work-actions">
        <button class="btn" data-action="listen-work">Listen to this work</button>
        ${
          ed.medium === "structured_marks"
            ? `
          <label class="sr-only" for="compare-select">Compare with edition</label>
          <select id="compare-select" class="select">
            <option value="">Compare with…</option>
            ${compareOptions}
          </select>
          ${
            state.compareWithEditionId
              ? `<button class="btn btn--small" data-action="toggle-compare-mode">${state.compareViewMode === "overlay" ? "Side-by-side" : "Overlay"}</button>
                 <button class="btn btn--small" data-action="clear-compare">Clear</button>`
              : ""
          }
        `
            : ""
        }
      </div>
    </div>
    <div class="sheet-frame">${sheetHtml}</div>
    ${ed.public_note ? `<p class="work-note">${esc(ed.public_note)}</p>` : ""}
    ${omissionHtml}
  `;
}

function renderDatum(): string {
  const snap = state.snapshot;
  if (!snap) return "";
  const dur = Math.max(snap.run.duration_seconds, 1);

  const editionById = new Map(snap.editions.map((e) => [e.edition_id, e]));
  const marksHtml: string[] = [];

  for (const ev of snap.events) {
    const pct = (computeDatumPosition(ev.elapsed_seconds, dur) * 100).toFixed(2);
    const tLabel = formatElapsed(ev.elapsed_seconds);

    if (
      (ev.event_type === "work_released" || ev.event_type === "turn_completed") &&
      typeof ev.payload.edition_id === "string"
    ) {
      const edId = ev.payload.edition_id;
      const ed = editionById.get(edId);
      const isSelected = edId === state.selectedEditionId;
      marksHtml.push(
        `<button class="datum-mark datum-mark--work${isSelected ? " datum-mark--selected" : ""}" style="left:${pct}%" data-action="select-edition" data-edition="${esc(edId)}" aria-label="${esc(`${tLabel} — ${ed?.title ?? edId} by ${ev.actor_id ?? "unknown"}`)}" title="${esc(`${tLabel} · ${ed?.title ?? edId}`)}">${esc((ed?.title ?? edId).slice(0, 1))}</button>`,
      );
    } else if (
      ev.event_type === "envelope_sent" ||
      (ev.event_type === "turn_completed" && !ev.payload.edition_id)
    ) {
      const envId =
        typeof ev.payload.envelope_id === "string"
          ? ev.payload.envelope_id
          : typeof ev.payload.inspected_envelope_id === "string"
            ? ev.payload.inspected_envelope_id
            : "";
      if (envId) {
        marksHtml.push(
          `<button class="datum-mark datum-mark--exchange" style="left:${pct}%" data-action="select-envelope" data-envelope="${esc(envId)}" aria-label="${esc(`${tLabel} — ${ev.summary}`)}" title="${esc(`${tLabel} · ${ev.summary}`)}"></button>`,
        );
      }
    } else if (ev.event_type === "provider_switched") {
      marksHtml.push(
        `<button class="datum-mark datum-mark--below" style="left:${pct}%" data-action="open-tab" data-tab="why" aria-label="${esc(`${tLabel} — ${ev.summary}`)}" title="${esc(`${tLabel} · ${ev.summary}`)}">P</button>`,
      );
    }
  }

  for (const x of snap.exclusions_noted) {
    const startMs = Date.parse(snap.run.started_at);
    const exclMs = Date.parse(x.timestamp);
    const elapsed = Number.isFinite(startMs) && Number.isFinite(exclMs) ? (exclMs - startMs) / 1000 : dur * 0.6;
    const pct = (computeDatumPosition(elapsed, dur) * 100).toFixed(2);
    marksHtml.push(
      `<button class="datum-mark datum-mark--below" style="left:${pct}%" data-action="open-tab" data-tab="why" aria-label="${esc(`Omission: ${x.reason}`)}" title="${esc(`Excluded: ${x.reason}`)}">×</button>`,
    );
  }

  let visitLine = "";
  if (state.savedVisitSeq > 0) {
    const lastSeenEv = snap.events.find((e) => e.seq === state.savedVisitSeq);
    if (lastSeenEv) {
      const pct = (computeDatumPosition(lastSeenEv.elapsed_seconds, dur) * 100).toFixed(2);
      visitLine = `<div class="datum-visit-marker" style="left:${pct}%" title="Last saved local visit"></div>`;
    }
  }

  const eventsToList = state.showSinceVisit
    ? filterEventsSinceVisit(snap.events, state.savedVisitSeq)
    : snap.events;

  const listItems =
    eventsToList.length === 0
      ? `<li class="card-muted">No new events since your last locally saved visit marker.</li>`
      : eventsToList
          .map((ev) => {
            const edId = typeof ev.payload.edition_id === "string" ? ev.payload.edition_id : "";
            const envId =
              typeof ev.payload.envelope_id === "string"
                ? ev.payload.envelope_id
                : typeof ev.payload.inspected_envelope_id === "string"
                  ? ev.payload.inspected_envelope_id
                  : "";
            const dataAttr = edId
              ? `data-action="select-edition" data-edition="${esc(edId)}"`
              : envId
                ? `data-action="select-envelope" data-envelope="${esc(envId)}"`
                : `data-action="open-tab" data-tab="why"`;
            return `
              <li>
                <button class="datum-list-btn" ${dataAttr}>
                  <span class="datum-list-time">${esc(formatElapsed(ev.elapsed_seconds))}</span>
                  <span>${esc(ev.summary)}</span>
                </button>
              </li>
            `;
          })
          .join("");

  return `
    <section class="datum-section" aria-label="Full residency timeline">
      <div class="datum-header">
        <span>Datum · 00:00 → ${esc(formatElapsed(dur))} (above: works &amp; exchanges · below: omissions &amp; switches)</span>
        <span>${state.showSinceVisit ? `Showing since seq #${state.savedVisitSeq}` : `${snap.events.length} recorded events`}</span>
      </div>
      <div class="datum-track">
        <div class="datum-axis"></div>
        ${visitLine}
        ${marksHtml.join("")}
        <div class="datum-ticks">
          <span>00:00</span>
          <span>${esc(formatElapsed(dur * 0.25))}</span>
          <span>${esc(formatElapsed(dur * 0.5))}</span>
          <span>${esc(formatElapsed(dur * 0.75))}</span>
          <span>${esc(formatElapsed(dur))}</span>
        </div>
      </div>
      <ul class="datum-list">${listItems}</ul>
    </section>
  `;
}

function renderCompareTab(): string {
  const cmp = state.comparison;
  if (!cmp) {
    return `
      <div class="card">
        <div class="card-kicker">Compare</div>
        <p class="card-muted">Select two structured-marks editions using “Compare with…” to test whether similarity reflects recorded inheritance or shared template convergence.</p>
      </div>
    `;
  }

  const envButtons = cmp.verified_envelope_ids
    .map(
      (id) =>
        `<button class="btn btn--small" data-action="select-envelope" data-envelope="${esc(id)}">Trace ${esc(id)}</button>`,
    )
    .join(" ");

  const cuesHtml = cmp.audio_cues
    .map(
      (c) => `
      <li class="cue-item${c.transfer_confirmed ? " cue-item--confirmed" : ""}">
        <span>${esc(c.label)}</span>
        <span>${c.transfer_confirmed ? "CONFIRMED" : `${Math.round(c.start_t * 100)}–${Math.round(c.end_t * 100)}%`}</span>
      </li>
    `,
    )
    .join("");

  return `
    <div class="card card--emphasis">
      <div class="card-kicker">Causal Classification</div>
      <h3 class="card-title">${esc(formatClassificationLabel(cmp.classification))}</h3>
      <p class="card-text">${esc(cmp.explanation)}</p>
      <dl class="kv-list">
        <dt>Reference</dt><dd>${esc(cmp.left_title)} (${esc(cmp.left_edition_id)})</dd>
        <dt>Active</dt><dd>${esc(cmp.right_title)} (${esc(cmp.right_edition_id)})</dd>
        <dt>Template</dt><dd>${esc(cmp.shared_template_id ?? "none shared")}</dd>
        <dt>Position match</dt><dd>${cmp.band_position_match ? "yes" : "no"}</dd>
        <dt>Width match</dt><dd>${cmp.band_width_match ? "yes" : "no"}</dd>
      </dl>
      ${envButtons ? `<div>${envButtons}</div>` : ""}
    </div>
    <div class="card">
      <div class="card-kicker">Listening Cues (${cmp.audio_cues.length})</div>
      <p class="card-muted">Secondary surface contact sounds only when causal transfer is verified.</p>
      <ul class="cue-list">${cuesHtml}</ul>
    </div>
  `;
}

function renderFollowTab(): string {
  const snap = state.snapshot;
  if (!snap || !snap.cohort) return "";

  const rosterHtml = snap.cohort.residents
    .map(
      (r) => `
      <button class="item-btn${r.resident_id === state.selectedResidentId ? " item-btn--selected" : ""}" data-action="select-resident" data-resident="${esc(r.resident_id)}">
        <span class="item-btn-top"><span>${esc(r.name)}</span><span>${esc(r.status)}</span></span>
        <span class="item-btn-sub">${esc(r.practice)}</span>
      </button>
    `,
    )
    .join("");

  const trail = state.residentTrail;
  const trailHtml = trail
    ? `
      <div class="card card--emphasis">
        <div class="card-kicker">Public Portrait · ${esc(trail.resident.resident_id)}</div>
        <h3 class="card-title">${esc(trail.resident.name)}</h3>
        <p class="card-text">${esc(trail.resident.disposition_summary)}</p>
        <dl class="kv-list">
          <dt>Assumption</dt><dd>${esc(trail.resident.provisional_assumption)}</dd>
          <dt>Materials</dt><dd>${esc(trail.resident.material_scope)}</dd>
          <dt>Works</dt><dd>${trail.editions.length}</dd>
          <dt>Envelopes</dt><dd>${trail.envelopes.length}</dd>
        </dl>
      </div>
      <div class="card">
        <div class="card-kicker">Released Works &amp; Public Events</div>
        <div class="list-stack">
          ${trail.editions
            .map(
              (ed) =>
                `<button class="btn btn--small" data-action="select-edition" data-edition="${esc(ed.edition_id)}">${esc(ed.title)} (${esc(ed.edition_id)})</button>`,
            )
            .join("")}
          ${trail.events
            .map((ev) => `<p class="card-muted">${esc(formatElapsed(ev.elapsed_seconds))} · ${esc(ev.summary)}</p>`)
            .join("")}
        </div>
      </div>
    `
    : "";

  return `<div class="list-stack">${rosterHtml}</div>${trailHtml}`;
}

function renderExchangeTab(): string {
  const snap = state.snapshot;
  if (!snap) return "";

  const listHtml =
    snap.envelopes.length === 0
      ? `<p class="card-muted">No envelopes were exchanged in this residency.</p>`
      : snap.envelopes
          .map(
            (env) => `
          <button class="item-btn${env.envelope_id === state.selectedEnvelopeId ? " item-btn--selected" : ""}" data-action="select-envelope" data-envelope="${esc(env.envelope_id)}">
            <span class="item-btn-top"><span>${esc(env.sender_id)} → ${esc(env.recipient_id)}</span><span>${esc(env.current_state)}</span></span>
            <span class="item-btn-sub">${esc(env.envelope_type)} · ${esc(env.statement)}</span>
          </button>
        `,
          )
          .join("");

  const detail = state.selectedEnvelope;
  const detailHtml = detail
    ? `
      <div class="card card--emphasis">
        <div class="card-kicker">Envelope · ${esc(detail.envelope_id)}</div>
        <h3 class="card-title">${esc(detail.sender_id)} → ${esc(detail.recipient_id)} (${esc(detail.envelope_type)})</h3>
        <p class="card-text">${esc(detail.statement)}</p>
        ${
          detail.work_edition_id
            ? `<div><button class="btn btn--small" data-action="select-edition" data-edition="${esc(detail.work_edition_id)}">Open attached ${esc(detail.work_edition_id)}</button></div>`
            : ""
        }
        <div class="card-kicker" style="margin-top:0.35rem">Recorded Transitions</div>
        <ol class="transition-chain">
          ${detail.transitions
            .map(
              (t) => `
            <li class="transition-step">
              <div class="transition-state">${esc(t.state)}</div>
              <div class="card-muted">${esc(t.note || t.timestamp)}</div>
            </li>
          `,
            )
            .join("")}
        </ol>
      </div>
    `
    : "";

  return `<div class="list-stack">${listHtml}</div>${detailHtml}`;
}

function renderWhyTab(): string {
  const snap = state.snapshot;
  if (!snap) return "";

  const cohortHtml = snap.cohort
    ? `
      <div class="card card--emphasis">
        <div class="card-kicker">Why These Residents?</div>
        <p class="card-text">${esc(snap.cohort.rationale)}</p>
        <dl class="kv-list">
          <dt>Model</dt><dd>${esc(snap.cohort.model_id)}</dd>
          <dt>Count</dt><dd>${snap.cohort.residents.length}</dd>
        </dl>
      </div>
      <div class="card">
        <div class="card-kicker">Acknowledged Blind Spot</div>
        <p class="card-text">${esc(snap.cohort.blind_spot)}</p>
      </div>
    `
    : "";

  const exclusionsHtml =
    snap.exclusions_noted.length === 0
      ? `<p class="card-muted">No exhibition-level omissions recorded.</p>`
      : snap.exclusions_noted
          .map(
            (x) => `
          <div class="card">
            <div class="card-kicker">Omission · ${esc(x.actor_id ?? "archive")}</div>
            <p class="card-text">${esc(x.reason)}</p>
            ${
              x.omitted_edition_id
                ? `<div><button class="btn btn--small" data-action="select-edition" data-edition="${esc(x.omitted_edition_id)}">Inspect omitted (${esc(x.omitted_edition_id)})</button></div>`
                : ""
            }
          </div>
        `,
          )
          .join("");

  const switches = snap.provider_switches ?? [];
  const switchesHtml =
    switches.length === 0
      ? `<p class="card-muted">No mid-run provider switches recorded.</p>`
      : switches
          .map(
            (s) =>
              `<div class="card"><div class="card-kicker">Provider Switch · ${esc(s.scope)}</div><p class="card-muted">${esc(s.old_provider ?? "none")} → ${esc(s.new_provider)} (${esc(s.reason)})</p></div>`,
          )
          .join("");

  return `${cohortHtml}${exclusionsHtml}${switchesHtml}`;
}

function render(): void {
  const root = document.getElementById("app");
  if (!root) return;

  const snap = state.snapshot;
  const runOptions = state.runs
    .map(
      (r) =>
        `<option value="${esc(r.run_id)}"${r.run_id === state.selectedRunId ? " selected" : ""}>${esc(r.run_id)} (${esc(r.status)})</option>`,
    )
    .join("");

  let marginContent = "";
  if (state.activeTab === "compare") marginContent = renderCompareTab();
  else if (state.activeTab === "follow") marginContent = renderFollowTab();
  else if (state.activeTab === "exchange") marginContent = renderExchangeTab();
  else marginContent = renderWhyTab();

  const bufferedBadge =
    state.bufferedEvents.length > 0
      ? `<button class="btn btn--active btn--small" data-action="return-to-live">Return to live (+${state.bufferedEvents.length})</button>`
      : "";

  root.innerHTML = `
    <div id="live-region" class="sr-only" aria-live="polite">${esc(state.announcement)}</div>
    <div class="shell">
      <header class="topbar">
        <div class="topbar-meta">
          <div class="brand-group">
            <span class="brand">EDDY</span>
            <span>Enacted Dialogue Dynamics · Investigation View (Read-Only)</span>
          </div>
          <div class="status-group">
            ${renderStatusBadge()}
            ${
              snap
                ? `<span>${esc(formatElapsed(snap.run.duration_seconds))} window · ${esc(snap.run.model_id)}</span>`
                : ""
            }
          </div>
        </div>
        <div class="question-row">
          <h1 class="question-title">${esc(snap ? snap.run.question : state.error ?? "No residency loaded")}</h1>
          <div class="controls-bar">
            <label class="sr-only" for="run-select">Select residency run</label>
            <select id="run-select" class="select">${runOptions || `<option>No runs available</option>`}</select>
            <button class="btn${audio.isEnabled() && !audio.isMuted() ? " btn--active" : ""}" data-action="toggle-listen">${audio.isEnabled() ? (audio.isMuted() ? "Unmute (M)" : "Listening (M)") : "Listen"}</button>
            <button class="btn${audio.isMono() ? " btn--active" : ""}" data-action="toggle-mono">Mono</button>
            <label class="vol-control">Vol <input id="vol-slider" type="range" min="0" max="1" step="0.05" value="0.45" /></label>
            <button class="btn${state.showSinceVisit ? " btn--active" : ""}" data-action="toggle-since-visit">Since my visit</button>
            <button class="btn btn--small" data-action="save-marker">Save marker</button>
            ${
              snap && snap.run.status === "live"
                ? `<button class="btn btn--small${state.viewPaused ? " btn--active" : ""}" data-action="toggle-pause">${state.viewPaused ? "Paused" : "Pause view"}</button>`
                : ""
            }
            ${bufferedBadge}
          </div>
        </div>
      </header>
      <div class="workspace">
        <main id="main-work" class="stage">
          <section class="work-viewport" aria-label="Selected work">
            ${state.error ? `<div class="callout"><span class="callout-label">Error</span><p class="card-text">${esc(state.error)}</p></div>` : renderActiveWork()}
          </section>
          ${renderDatum()}
        </main>
        <aside class="margin" aria-label="Investigation margin">
          <div class="tabs" role="tablist">
            <button role="tab" aria-selected="${state.activeTab === "compare"}" class="tab-btn${state.activeTab === "compare" ? " tab-btn--active" : ""}" data-action="open-tab" data-tab="compare">Compare</button>
            <button role="tab" aria-selected="${state.activeTab === "follow"}" class="tab-btn${state.activeTab === "follow" ? " tab-btn--active" : ""}" data-action="open-tab" data-tab="follow">Follow</button>
            <button role="tab" aria-selected="${state.activeTab === "exchange"}" class="tab-btn${state.activeTab === "exchange" ? " tab-btn--active" : ""}" data-action="open-tab" data-tab="exchange">Trace</button>
            <button role="tab" aria-selected="${state.activeTab === "why"}" class="tab-btn${state.activeTab === "why" ? " tab-btn--active" : ""}" data-action="open-tab" data-tab="why">Why</button>
          </div>
          <div class="margin-body" role="tabpanel">${marginContent}</div>
        </aside>
      </div>
    </div>
  `;

  bindEvents();
}

function bindEvents(): void {
  const runSelect = document.getElementById("run-select") as HTMLSelectElement | null;
  runSelect?.addEventListener("change", () => {
    if (runSelect.value) void loadRun(runSelect.value);
  });

  const compareSelect = document.getElementById("compare-select") as HTMLSelectElement | null;
  compareSelect?.addEventListener("change", () => {
    state.compareWithEditionId = compareSelect.value || null;
    void refreshComparison().then(() => {
      state.activeTab = "compare";
      render();
    });
  });

  const volSlider = document.getElementById("vol-slider") as HTMLInputElement | null;
  volSlider?.addEventListener("input", () => {
    audio.setVolume(Number.parseFloat(volSlider.value));
  });

  document.querySelectorAll<HTMLElement>("[data-action]").forEach((el) => {
    el.addEventListener("click", () => {
      const action = el.dataset.action;
      if (action === "select-edition" && el.dataset.edition) {
        void selectEdition(el.dataset.edition);
      } else if (action === "select-resident" && el.dataset.resident) {
        void selectResident(el.dataset.resident);
      } else if (action === "select-envelope" && el.dataset.envelope) {
        void selectEnvelope(el.dataset.envelope);
      } else if (action === "open-tab" && el.dataset.tab) {
        state.activeTab = el.dataset.tab as MarginTab;
        render();
      } else if (action === "listen-work") {
        void playSelectedWork();
      } else if (action === "toggle-listen") {
        if (!audio.isEnabled()) {
          void audio.enable().then(() => playSelectedWork());
        } else {
          audio.setMuted(!audio.isMuted());
          render();
        }
      } else if (action === "toggle-mono") {
        audio.setMono(!audio.isMono());
        render();
      } else if (action === "toggle-compare-mode") {
        state.compareViewMode = state.compareViewMode === "overlay" ? "side" : "overlay";
        render();
      } else if (action === "clear-compare") {
        state.compareWithEditionId = null;
        state.comparison = null;
        render();
      } else if (action === "toggle-since-visit") {
        state.showSinceVisit = !state.showSinceVisit;
        render();
      } else if (action === "save-marker" && state.selectedRunId && state.snapshot) {
        saveVisitSeq(state.selectedRunId, state.snapshot.last_seq);
        state.savedVisitSeq = state.snapshot.last_seq;
        announce(`Saved local browser visit marker at event #${state.savedVisitSeq}.`);
        render();
      } else if (action === "toggle-pause") {
        state.viewPaused = !state.viewPaused;
        render();
      } else if (action === "return-to-live" && state.snapshot) {
        state.viewPaused = false;
        const flushed = state.bufferedEvents.splice(0);
        for (const ev of flushed) {
          if (!state.snapshot.events.some((e) => e.seq === ev.seq)) {
            state.snapshot.events.push(ev);
            state.snapshot.last_seq = Math.max(state.snapshot.last_seq, ev.seq);
          }
        }
        render();
      }
    });
  });
}

// Keyboard shortcut: M toggles immediate mute
window.addEventListener("keydown", (ev) => {
  if (
    ev.key.toLowerCase() === "m" &&
    !(ev.target instanceof HTMLInputElement) &&
    !(ev.target instanceof HTMLSelectElement) &&
    !(ev.target instanceof HTMLTextAreaElement)
  ) {
    if (audio.isEnabled()) {
      audio.setMuted(!audio.isMuted());
      announce(audio.isMuted() ? "Audio muted." : "Audio unmuted.");
      render();
    }
  }
});

async function bootstrap(): Promise<void> {
  try {
    state.runs = await fetchRuns();
    if (state.runs.length > 0) {
      const requested = new URLSearchParams(window.location.search).get("run");
      const preferred =
        (requested ? state.runs.find((r) => r.run_id === requested) : undefined) ??
        state.runs.find((r) => r.run_id === "rehearsal-erased-line-01") ??
        state.runs[0];
      await loadRun(preferred.run_id);
      return;
    }
  } catch (err) {
    state.error = err instanceof Error ? err.message : String(err);
  }
  render();
}

void bootstrap();
