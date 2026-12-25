import "./styles.css";

import { fetchRuns } from "./api";
import type { MediumType, RunRecord } from "./types";

const TOKEN_KEY = "eddy.operator_token";

interface OperatorState {
  token: string;
  runs: RunRecord[];
  selectedRunId: string;
  busy: boolean;
  outputText: string;
  errorText: string;
}

function getSessionToken(): string {
  try {
    return window.sessionStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

function saveSessionToken(token: string): void {
  try {
    if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
    else window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Ignore storage errors
  }
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const state: OperatorState = {
  token: getSessionToken(),
  runs: [],
  selectedRunId: "",
  busy: false,
  outputText: "",
  errorText: "",
};

async function refreshRuns(): Promise<void> {
  try {
    state.runs = await fetchRuns();
    if (!state.selectedRunId && state.runs.length > 0) {
      state.selectedRunId = state.runs[0].run_id;
    }
  } catch (err) {
    state.errorText = err instanceof Error ? err.message : String(err);
  }
}

function render(): void {
  const root = document.getElementById("operator-app");
  if (!root) return;

  const runOptions = state.runs
    .map(
      (r) =>
        `<option value="${esc(r.run_id)}"${r.run_id === state.selectedRunId ? " selected" : ""}>${esc(r.run_id)} (${esc(r.status)})</option>`,
    )
    .join("");

  root.innerHTML = `
    <div class="shell">
      <header class="topbar">
        <div class="topbar-meta">
          <div class="brand-group">
            <span class="brand">EDDY</span>
            <span>Operator Control Surface (Token-Gated)</span>
          </div>
          <div class="status-group">
            <a class="btn btn--small" href="${state.selectedRunId ? `/?run=${encodeURIComponent(state.selectedRunId)}` : "/"}">Open Exhibition View</a>
          </div>
        </div>
        <div class="question-row">
          <h1 class="question-title">Launch &amp; Step Residencies</h1>
          <div class="controls-bar">
            <label class="vol-control">
              Operator Token
              <input id="op-token" class="select" type="password" value="${esc(state.token)}" placeholder="X-Operator-Token" style="width:210px" />
            </label>
          </div>
        </div>
      </header>

      <div class="workspace">
        <main class="stage" style="padding:1.25rem;gap:1rem">
          <section class="card card--emphasis">
            <div class="card-kicker">Launch New Residency</div>
            <form id="launch-form" style="display:flex;flex-direction:column;gap:0.75rem;margin-top:0.35rem">
              <label style="display:flex;flex-direction:column;gap:0.25rem">
                <span class="card-kicker">Curatorial Question</span>
                <textarea id="f-question" class="select" rows="3" style="width:100%;font-family:var(--sans);font-size:0.95rem">Can a line be erased if others have learned to avoid it?</textarea>
              </label>

              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:0.65rem">
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Duration (sec)</span>
                  <input id="f-duration" class="select" type="number" min="60" value="3600" />
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Min Residents</span>
                  <input id="f-min-res" class="select" type="number" min="1" max="12" value="2" />
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Max Residents</span>
                  <input id="f-max-res" class="select" type="number" min="1" max="12" value="4" />
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Initial Steps</span>
                  <input id="f-steps" class="select" type="number" min="0" max="100" value="0" />
                </label>
              </div>

              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:0.65rem">
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Condition</span>
                  <select id="f-condition" class="select">
                    <option value="contact" selected>contact</option>
                    <option value="isolated">isolated</option>
                    <option value="solo">solo</option>
                  </select>
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Data Classification</span>
                  <select id="f-classification" class="select">
                    <option value="local_only">local_only</option>
                    <option value="cloud_eligible" selected>cloud_eligible</option>
                  </select>
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Resident Provider</span>
                  <select id="f-provider" class="select">
                    <option value="mock">mock</option>
                    <option value="nvidia" selected>nvidia</option>
                    <option value="openrouter">openrouter</option>
                    <option value="sokaris">sokaris</option>
                    <option value="openai_compat">openai_compat</option>
                  </select>
                </label>
                <label style="display:flex;flex-direction:column;gap:0.2rem">
                  <span class="card-kicker">Orchestrator Override</span>
                  <select id="f-orch-provider" class="select">
                    <option value="" selected>(inherit)</option>
                    <option value="mock">mock</option>
                    <option value="nvidia">nvidia</option>
                    <option value="openrouter">openrouter</option>
                    <option value="sokaris">sokaris</option>
                    <option value="openai_compat">openai_compat</option>
                  </select>
                </label>
              </div>

              <div style="display:flex;flex-wrap:wrap;gap:0.9rem;align-items:center">
                <span class="card-kicker">Permitted Media:</span>
                <label class="vol-control"><input id="m-text" type="checkbox" checked /> text</label>
                <label class="vol-control"><input id="m-marks" type="checkbox" checked /> structured_marks</label>
                <label class="vol-control"><input id="m-p5" type="checkbox" /> p5_source</label>
              </div>

              <div style="display:flex;gap:0.5rem;align-items:center">
                <button id="launch-btn" class="btn btn--active" type="submit" ${state.busy ? "disabled" : ""}>${state.busy ? "Working…" : "Launch Residency"}</button>
                <span class="card-muted">Cloud providers require <code>cloud_eligible</code>.</span>
              </div>
            </form>
          </section>

          <section class="card">
            <div class="card-kicker">Step Existing Residency</div>
            <div style="display:flex;flex-wrap:wrap;gap:0.5rem;align-items:center;margin-top:0.25rem">
              <select id="op-run-select" class="select">${runOptions || `<option value="">No runs found</option>`}</select>
              <label class="vol-control">Steps <input id="op-step-count" class="select" type="number" min="1" max="20" value="3" style="width:70px" /></label>
              <select id="op-step-provider" class="select">
                <option value="" selected>(default)</option>
                <option value="mock">mock</option>
                <option value="nvidia">nvidia</option>
                <option value="openrouter">openrouter</option>
                <option value="sokaris">sokaris</option>
                <option value="openai_compat">openai_compat</option>
              </select>
              <button id="step-btn" class="btn" type="button" ${state.busy || !state.selectedRunId ? "disabled" : ""}>Step Turns</button>
              <button id="refresh-btn" class="btn btn--small" type="button">Refresh Runs</button>
            </div>
          </section>
        </main>

        <aside class="margin" aria-label="Operator output">
          <div class="margin-body">
            <div class="card">
              <div class="card-kicker">Status &amp; Result</div>
              ${
                state.errorText
                  ? `<p class="card-text" style="border-left:2px solid var(--fg-bright);padding-left:0.6rem">${esc(state.errorText)}</p>`
                  : state.outputText
                    ? `<pre style="margin:0;white-space:pre-wrap;word-break:break-word;font-family:var(--mono);font-size:0.74rem;color:var(--fg)">${esc(state.outputText)}</pre>`
                    : `<p class="card-muted">Enter your operator token (<code>EDDY_OPERATOR_TOKEN</code>) to launch or step a residency. Public viewers on <code>/</code> remain strictly read-only.</p>`
              }
            </div>
          </div>
        </aside>
      </div>
    </div>
  `;

  bindEvents();
}

function bindEvents(): void {
  const tokenInput = document.getElementById("op-token") as HTMLInputElement | null;
  tokenInput?.addEventListener("input", () => {
    state.token = tokenInput.value;
    saveSessionToken(state.token);
  });

  const runSelect = document.getElementById("op-run-select") as HTMLSelectElement | null;
  runSelect?.addEventListener("change", () => {
    state.selectedRunId = runSelect.value;
    render();
  });

  document.getElementById("refresh-btn")?.addEventListener("click", () => {
    void refreshRuns().then(render);
  });

  document.getElementById("launch-form")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    void handleLaunch();
  });

  document.getElementById("step-btn")?.addEventListener("click", () => {
    void handleStep();
  });
}

async function handleLaunch(): Promise<void> {
  const question = (document.getElementById("f-question") as HTMLTextAreaElement).value.trim();
  const durationSeconds = Number((document.getElementById("f-duration") as HTMLInputElement).value);
  const minRes = Number((document.getElementById("f-min-res") as HTMLInputElement).value);
  const maxRes = Number((document.getElementById("f-max-res") as HTMLInputElement).value);
  const initialSteps = Number((document.getElementById("f-steps") as HTMLInputElement).value);
  const condition = (document.getElementById("f-condition") as HTMLSelectElement).value;
  const classification = (document.getElementById("f-classification") as HTMLSelectElement).value;
  const provider = (document.getElementById("f-provider") as HTMLSelectElement).value;
  const orchProvider = (document.getElementById("f-orch-provider") as HTMLSelectElement).value;

  const permittedMedia: MediumType[] = [];
  if ((document.getElementById("m-text") as HTMLInputElement).checked) permittedMedia.push("text");
  if ((document.getElementById("m-marks") as HTMLInputElement).checked)
    permittedMedia.push("structured_marks");
  if ((document.getElementById("m-p5") as HTMLInputElement).checked)
    permittedMedia.push("p5_source");

  const qs = new URLSearchParams({
    provider,
    initial_steps: String(Math.max(0, initialSteps)),
  });
  if (orchProvider) qs.set("orchestrator_provider", orchProvider);

  state.busy = true;
  state.errorText = "";
  state.outputText = "";
  render();

  try {
    const resp = await fetch(`/operator/runs/launch?${qs}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Operator-Token": state.token,
      },
      body: JSON.stringify({
        question,
        duration_seconds: durationSeconds,
        min_residents: minRes,
        max_residents: maxRes,
        condition,
        data_classification: classification,
        permitted_media: permittedMedia,
      }),
    });
    const body = await resp.json();
    if (!resp.ok) {
      state.errorText = `HTTP ${resp.status}: ${JSON.stringify(body.detail ?? body, null, 2)}`;
    } else {
      state.selectedRunId = body.launch?.run_id ?? state.selectedRunId;
      state.outputText = JSON.stringify(body, null, 2);
      await refreshRuns();
    }
  } catch (err) {
    state.errorText = err instanceof Error ? err.message : String(err);
  } finally {
    state.busy = false;
    render();
  }
}

async function handleStep(): Promise<void> {
  if (!state.selectedRunId) return;
  const steps = Number((document.getElementById("op-step-count") as HTMLInputElement).value);
  const provider = (document.getElementById("op-step-provider") as HTMLSelectElement).value;
  const qs = new URLSearchParams({ steps: String(Math.max(1, steps)) });
  if (provider) qs.set("provider", provider);

  state.busy = true;
  state.errorText = "";
  render();

  try {
    const resp = await fetch(
      `/operator/runs/${encodeURIComponent(state.selectedRunId)}/step?${qs}`,
      {
        method: "POST",
        headers: {
          "X-Operator-Token": state.token,
        },
      },
    );
    const body = await resp.json();
    if (!resp.ok) {
      state.errorText = `HTTP ${resp.status}: ${JSON.stringify(body.detail ?? body, null, 2)}`;
    } else {
      state.outputText = JSON.stringify(body, null, 2);
      await refreshRuns();
    }
  } catch (err) {
    state.errorText = err instanceof Error ? err.message : String(err);
  } finally {
    state.busy = false;
    render();
  }
}

void refreshRuns().then(render);
