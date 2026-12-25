/**
 * Opt-in tactile Web Audio listening engine.
 *
 * Invariants:
 * - Never constructs or resumes AudioContext until explicitly requested by the visitor.
 * - Plays ONLY recorded strokes, interruption silences, and detour arcs.
 * - Schedules a secondary surface transfer contact IF AND ONLY IF cue.transfer_confirmed === true.
 */

import type { AudioCue } from "../types";

export type ScheduledTactileEventKind =
  | "stroke"
  | "gap_silence"
  | "transfer_contact"
  | "detour";

export interface ScheduledTactileEvent {
  cue_id: string;
  kind: ScheduledTactileEventKind;
  startSec: number;
  endSec: number;
  label: string;
}

const PAN_SLOTS = [-0.55, -0.18, 0.18, 0.55] as const;

export function scheduleCueTimeline(
  cues: AudioCue[],
  durationSec = 4.5,
): ScheduledTactileEvent[] {
  const safeDur = Math.max(0.5, durationSec);
  const events: ScheduledTactileEvent[] = [];

  for (const cue of cues) {
    const startSec = Math.max(0, Math.min(safeDur, cue.start_t * safeDur));
    const endSec = Math.max(startSec + 0.04, Math.min(safeDur, cue.end_t * safeDur));

    if (cue.kind === "friction_stroke") {
      events.push({
        cue_id: cue.cue_id,
        kind: "stroke",
        startSec,
        endSec,
        label: cue.label,
      });
    } else if (cue.kind === "interruption_gap") {
      events.push({
        cue_id: cue.cue_id,
        kind: "gap_silence",
        startSec,
        endSec,
        label: cue.label,
      });
      // Transfer contact ONLY when causal provenance is confirmed.
      if (cue.transfer_confirmed) {
        events.push({
          cue_id: `${cue.cue_id}-transfer`,
          kind: "transfer_contact",
          startSec,
          endSec: Math.min(safeDur, startSec + 0.18),
          label: `confirmed transfer (${cue.envelope_id ?? "lineage"})`,
        });
      }
    } else if (cue.kind === "detour_arc") {
      events.push({
        cue_id: cue.cue_id,
        kind: "detour",
        startSec,
        endSec,
        label: cue.label,
      });
    }
  }

  return events.sort((a, b) => a.startSec - b.startSec);
}

export class TactileAudioEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private activeNodes: AudioNode[] = [];
  private rafId: number | null = null;
  private muted = false;
  private mono = false;
  private volume = 0.45;
  private enabled = false;

  isEnabled(): boolean {
    return this.enabled;
  }

  isMuted(): boolean {
    return this.muted;
  }

  isMono(): boolean {
    return this.mono;
  }

  async enable(): Promise<void> {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = this.muted ? 0 : this.volume;
      this.masterGain.connect(this.ctx.destination);
      this.noiseBuffer = this.createPaperNoiseBuffer(this.ctx, 2.0);
    }
    if (this.ctx.state === "suspended") {
      await this.ctx.resume();
    }
    this.enabled = true;
  }

  disable(): void {
    this.stop();
    this.enabled = false;
  }

  setMuted(muted: boolean): void {
    this.muted = muted;
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(this.muted ? 0 : this.volume, this.ctx.currentTime, 0.015);
    }
  }

  setVolume(vol: number): void {
    this.volume = Math.max(0, Math.min(1, vol));
    if (this.masterGain && this.ctx && !this.muted) {
      this.masterGain.gain.setTargetAtTime(this.volume, this.ctx.currentTime, 0.02);
    }
  }

  setMono(mono: boolean): void {
    this.mono = mono;
  }

  stop(): void {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    for (const node of this.activeNodes) {
      try {
        if ("stop" in node && typeof (node as AudioScheduledSourceNode).stop === "function") {
          (node as AudioScheduledSourceNode).stop();
        }
        node.disconnect();
      } catch {
        // Ignore already-stopped nodes
      }
    }
    this.activeNodes = [];
  }

  async playWorkCues(
    cues: AudioCue[],
    options?: {
      durationSec?: number;
      inquiryIndex?: number;
      onProgress?: (t: number | null) => void;
    },
  ): Promise<void> {
    await this.enable();
    if (!this.ctx || !this.masterGain || !this.noiseBuffer) return;

    this.stop();
    const durationSec = options?.durationSec ?? 4.5;
    const inquiryIdx = options?.inquiryIndex ?? 0;
    const panVal = this.mono ? 0 : PAN_SLOTS[Math.abs(inquiryIdx) % PAN_SLOTS.length];
    const schedule = scheduleCueTimeline(cues, durationSec);
    const t0 = this.ctx.currentTime + 0.04;

    const panner = this.ctx.createStereoPanner();
    panner.pan.value = panVal;
    panner.connect(this.masterGain);
    this.activeNodes.push(panner);

    for (const ev of schedule) {
      const start = t0 + ev.startSec;
      const end = t0 + ev.endSec;
      const dur = Math.max(0.03, end - start);

      if (ev.kind === "stroke") {
        this.schedulePaperFriction(panner, start, dur, 1450, 0.16);
      } else if (ev.kind === "detour") {
        this.scheduleDetourArc(panner, start, dur);
      } else if (ev.kind === "transfer_contact") {
        this.scheduleTransferContact(panner, start);
      }
    }

    const onProgress = options?.onProgress;
    if (onProgress) {
      const tick = () => {
        if (!this.ctx) return;
        const elapsed = this.ctx.currentTime - t0;
        if (elapsed >= durationSec) {
          onProgress(null);
          this.rafId = null;
          return;
        }
        onProgress(Math.max(0, Math.min(1, elapsed / durationSec)));
        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }
  }

  private schedulePaperFriction(
    dest: AudioNode,
    start: number,
    dur: number,
    centerHz: number,
    gainPeak: number,
  ): void {
    if (!this.ctx || !this.noiseBuffer) return;
    const src = this.ctx.createBufferSource();
    src.buffer = this.noiseBuffer;
    src.loop = true;

    const filter = this.ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.value = centerHz;
    filter.Q.value = 1.6;

    const gain = this.ctx.createGain();
    const fade = Math.min(0.05, dur * 0.2);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.linearRampToValueAtTime(gainPeak, start + fade);
    gain.gain.setValueAtTime(gainPeak, Math.max(start + fade, start + dur - fade));
    gain.gain.exponentialRampToValueAtTime(0.0001, start + dur);

    src.connect(filter);
    filter.connect(gain);
    gain.connect(dest);
    src.start(start);
    src.stop(start + dur + 0.02);
    this.activeNodes.push(src, filter, gain);
  }

  private scheduleDetourArc(dest: AudioNode, start: number, dur: number): void {
    if (!this.ctx || !this.noiseBuffer) return;
    const src = this.ctx.createBufferSource();
    src.buffer = this.noiseBuffer;
    src.loop = true;

    const filter = this.ctx.createBiquadFilter();
    filter.type = "bandpass";
    filter.Q.value = 2.4;
    filter.frequency.setValueAtTime(900, start);
    filter.frequency.linearRampToValueAtTime(1650, start + dur / 2);
    filter.frequency.linearRampToValueAtTime(900, start + dur);

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.linearRampToValueAtTime(0.11, start + dur * 0.2);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + dur);

    src.connect(filter);
    filter.connect(gain);
    gain.connect(dest);
    src.start(start);
    src.stop(start + dur + 0.02);
    this.activeNodes.push(src, filter, gain);
  }

  private scheduleTransferContact(dest: AudioNode, start: number): void {
    if (!this.ctx) return;
    // Brief coarser secondary-surface tap + dry grain marking confirmed inheritance only
    this.schedulePaperFriction(dest, start, 0.14, 720, 0.22);

    const osc = this.ctx.createOscillator();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(210, start);
    osc.frequency.exponentialRampToValueAtTime(120, start + 0.09);

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.linearRampToValueAtTime(0.16, start + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.11);

    osc.connect(gain);
    gain.connect(dest);
    osc.start(start);
    osc.stop(start + 0.12);
    this.activeNodes.push(osc, gain);
  }

  private createPaperNoiseBuffer(ctx: AudioContext, seconds: number): AudioBuffer {
    const length = Math.floor(ctx.sampleRate * seconds);
    const buf = ctx.createBuffer(1, length, ctx.sampleRate);
    const data = buf.getChannelData(0);
    // Deterministic seeded LCG for repeatable pink-ish paper texture
    let seed = 0x5f3759df;
    let last = 0;
    for (let i = 0; i < length; i += 1) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const white = (seed / 0xffffffff) * 2 - 1;
      last = (last + 0.04 * white) / 1.04;
      data[i] = Math.max(-1, Math.min(1, last * 2.4 + white * 0.25));
    }
    return buf;
  }
}
