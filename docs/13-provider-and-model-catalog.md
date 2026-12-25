# 13 · Provider and Model Catalog

**Pricing & catalog snapshot · 25 December 2026**  
Reference guide for EDDY's modular multi-provider setup and prototyping/production model selection.

## Two LLM Roles in EDDY

EDDY separates model selection into two roles so you can pair a stronger planner with a faster, cheaper general-use model:

| Role | Where it runs | Needs | Config keys |
| --- | --- | --- | --- |
| **Launch Orchestrator** | `eddy/orchestrator/launch.py` (once per residency run) | Curatorial judgment, non-cliché role/disposition/skill design, strict JSON schema adherence | `EDDY_ORCHESTRATOR_PROVIDER`, `EDDY_ORCHESTRATOR_MODEL` (falls back to `EDDY_LLM_MODE` / `EDDY_LLM_MODEL`) |
| **General-Use / Residents** | Scheduler turns (`eddy/scheduler/runner.py`) & specialists (high volume) | Low latency, low cost, consistent persona/voice, reliable `response_format: json_object` | `EDDY_LLM_MODE`, `EDDY_LLM_MODEL` |

Because the orchestrator runs only once per residency launch, using a stronger model there adds negligible cost compared to resident turns.

## Configured Modular Providers

All five providers are registered automatically by `eddy.providers.registry.build_provider_router()`. Switch providers or models anytime via `.env` or CLI flags (`--provider`, `--orchestrator-provider`).

| Provider ID | Default Base URL | API Key Env Var | Locality | Notes |
| --- | --- | --- | --- | --- |
| `mock` | *(in-process)* | *(none)* | `local` | Deterministic offline default for tests and CI. |
| `openai_compat` | `http://127.0.0.1:8080/v1` (`EDDY_LLM_BASE_URL`) | `EDDY_LLM_API_KEY` | `local` | Local `llama-server`, vLLM, SGLang, or Ollama on Spark/dev machine. |
| `nvidia` | `https://integrate.api.nvidia.com/v1` (`EDDY_NVIDIA_BASE_URL`) | `EDDY_NVIDIA_API_KEY` | `cloud` | Free rate-limited prototyping endpoints via NVIDIA Build (NIM). |
| `openrouter` | `https://openrouter.ai/api/v1` (`EDDY_OPENROUTER_BASE_URL`) | `EDDY_OPENROUTER_API_KEY` | `cloud` | Unified gateway with `$0` free fallbacks and ultra-cheap open-weight models. |
| `sokaris` | `https://token.sokaris.com.cn/v1` (`EDDY_SOKARIS_BASE_URL`) | `EDDY_SOKARIS_API_KEY` | `cloud` | China-friendly gateway with RMB convenience and competitive Qwen/Claude/GPT rates. |

> **Locality Policy (`local_only` vs `cloud_eligible`):**  
> `LaunchSpec.data_classification` defaults to `"local_only"`. Routing a `local_only` request to any `cloud` provider (`nvidia`, `openrouter`, `sokaris`) raises `ProviderPolicyError` before any network call. For cloud prototyping runs, pass `--data-classification cloud_eligible` to `eddy launch` (or set `"data_classification": "cloud_eligible"` in API payloads).

---

## 1. NVIDIA Build (`nvidia` · Free Prototyping Tier)

- **Endpoint:** `https://integrate.api.nvidia.com/v1`
- **Catalog:** `https://build.nvidia.com/models`
- **Tradeoff:** Free developer endpoints with no credit card required, but rate-limited and subject to peak-hour queuing on high-traffic models.

### Orchestrator Candidates

| Model ID | Size (Total / Active) | Strengths for EDDY | Tradeoffs |
| --- | --- | --- | --- |
| `moonshotai/kimi-k3.1-pro` | ~3T-class | Strongest agentic/reasoning weight class; advertises `supports_structured_output`, `supports_thinking`, `supports_tools`, 1M ctx. | Higher traffic; watch for rate limits / latency. |
| `thinkingmachines/inkling-2-small` | 594B / 17B active | Multimodal sparse MoE built for complex reasoning and agentic workflows; lower traffic than Kimi/Nemotron. | Newer endpoint; verify strict JSON reliability. |
| `stepfun-ai/step-5-preview` | ~600B / 27B active | Multimodal MoE (1M ctx) strong on reasoning and knowledge work; good alternative if others feel coding-biased. | Preview endpoint; occasional quirks possible. |
| `nvidia/nemotron-3-ultra-550b-a55b` | 550B / 55B active | Hybrid Mamba-Transformer MoE (1M ctx); battle-tested for planning and tool calling. | Heavy traffic; prose can feel slightly more technical. |

### General-Use / Resident Candidates

| Model ID | Size (Total / Active) | Why it fits Residents | Watch-outs |
| --- | --- | --- | --- |
| `z-ai/glm-5.3-flash` | 320B / 18B active | Strong general prose, reasoning, and multimodal capability while staying fast. | Heavier per token than 3B-active MoEs. |
| `minimaxai/minimax-m3.1-flash` | MoE Flash | Native multimodal MoE tuned for agentic workflows; strong conversational flow. | Popular endpoint; watch for 429s. |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 120B / 12B active | Balanced speed, reasoning, tool calling, and native image/visual mark reading. | High traffic; watch for 429s. |
| `thinkingmachines/inkling-2-mini` | 26.4B / 3.5B active | Looped-layer sparse MoE (deeper reasoning per param), 1M ctx, multimodal, light traffic. **Downloadable for Spark parity.** | Newer endpoint; test JSON adherence first. |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | 30B / 3B active | Very fast workhorse for high-turn loops. **Downloadable for Spark parity.** | Less nuanced creative prose than GLM/MiniMax. |
| `qwen/qwen4-35b-a3b` | 35B / 3B active | Fast MoE with 1M ctx and native structured output. Listed in `/v1/models`. | Confirm free-endpoint status on your NVIDIA account. |
| `nvidia/nemotron-3.5-bolt-e4b` | Compact (~4B eff.) | Fastest option for rapid smoke/plumbing tests. | Too small for rich curatorial residency dialogue. |

### Live Probe Results (25 December 2026, 20s timeout)

| Model ID | Status | Latency | Notes |
| --- | --- | --- | --- |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | `200 OK` | `~2.3s` | Clean strict JSON (`{"ok": true}`). **Current resident pick.** |
| `thinkingmachines/inkling-2-small` | `200 OK` | `~20s` | Clean strict JSON (`{"ok": true}`). **Current orchestrator pick.** |
| `qwen/qwen4-35b-a3b` | `200 OK` | `~11.8s` | Clean strict JSON (`{"ok": true}`). Solid backup. |
| `thinkingmachines/inkling-2-mini` | `200 OK` | `~2.3s` | Emits thinking tokens first — use `max_tokens >= 512`. |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | `200 OK` | `~3.7s` | Emits thinking tokens first — use `max_tokens >= 512`. |
| `moonshotai/kimi-k3.1-pro` | `ReadTimeout` | `>20s` | Timed out under free-tier congestion (retest later). |
| `z-ai/glm-5.3-flash` | `ReadTimeout` | `>20s` | Timed out with both `response_format=json_object` and off. |
| `stepfun-ai/step-5-preview` | `ReadTimeout` | `>20s` | Timed out under free-tier congestion. |
| `minimaxai/minimax-m3.1-flash` | `ReadTimeout` | `>20s` | Timed out under free-tier congestion. |
| `nvidia/nemotron-3-ultra-550b-a55b` | `404 Not Found` | `~1.6s` | Function not found on free endpoint during probe. |

> **Token budget note:** NVIDIA's reasoning models spend internal thinking tokens out of `max_tokens`. At `max_tokens=128`, both `nemotron-3.5-super-vl-120b-a12b` and `inkling-2-small` stopped with `finish_reason="length"`; at `max_tokens=1024`, both returned clean JSON (`4.8s` and `36.8s`). EDDY's launch orchestrator already uses `>= 1200`.

### Non-Chat Utilities (For Future Stages)

- `nvidia/nemotron-3.5-decision-8b` and `perplexity-ai/pplx-decider-v1.3`: Serve `/v1/decisions` (not `/v1/chat/completions`) — potential fast routing/scoring/convergence detectors later.
- `fastino/gliner2-pii` and `nvidia/llama-3.1-nemotron-safety-guard-8b-v3`: Lightweight PII extraction and moderation if exhibition feeds become public.

---

## 2. OpenRouter (`openrouter`)

- **Endpoint:** `https://openrouter.ai/api/v1`
- **Catalog:** `https://openrouter.ai/models`
- **Pricing:** USD per 1M tokens (input / output), snapshot 2026-12-25.

### Free Fallback Tier (`$0 / $0`)

| Role | Model IDs |
| --- | --- |
| **Orchestrator** | `nvidia/nemotron-3-ultra-550b-a55b:free`, `z-ai/glm-5.3:free` |
| **General-use** | `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3.5-super-vl:free` |

### Ultra-Cheap Paid Tier

| Role | Model ID | Input / 1M | Output / 1M | Context |
| --- | --- | --- | --- | --- |
| **Resident (ultra-cheap)** | `deepseek/deepseek-v4.1-flash-1214` | $0.013 | $0.21 | 1M |
| **Resident (ultra-cheap)** | `qwen/qwen4-35b-a3b` | $0.02 | $0.15 | 1M |
| **Resident (balanced)** | `z-ai/glm-5.3-flash` | $0.075 | $0.25 | 1M |
| **Resident (strong prose)** | `anthropic/claude-haiku-5.5` | $0.10 | $0.50 | 1M |
| **Resident (strong prose)** | `openai/gpt-6-luna` | $0.10 | $0.50 | 1.05M |
| **Orchestrator (cheap)** | `z-ai/glm-5.3` | $0.45 | $2.00 | 1M |
| **Orchestrator (cheap)** | `deepseek/deepseek-v4-pro` | $0.89 | $1.51 | 1M |
| **Orchestrator (higher prose)** | `openai/gpt-6.1-terra` | $1.00 | $5.00 | 1.05M |
| **Orchestrator (higher prose)** | `anthropic/claude-sonnet-5.5` | $2.00 | $10.00 | 1M |

---

## 3. Sokaris Token (`sokaris`)

- **Endpoint:** `https://token.sokaris.com.cn/v1`
- **Pricing:** `https://token.sokaris.com.cn/pricing` (USD per 1M tokens, snapshot 2026-12-25)

### Group Ratio & Pricing Warnings

- `国内模型组`, `海外模型组`, `Claude-eco`, and `Gpt-eco` use **`1.0x`** group ratio.
- The `OpenRouter` group carries a **`1.2x`** multiplier — prefer native aliases (e.g., `claude-sonnet-5-5`, `claude-haiku-5-5`) over `anthropic/...` prefixed aliases.
- **Avoid for now:** `gemini-3.8-flash`, `gemini-3.7-flash`, and `gemini-3.1-flash-lite` currently report placeholder `75.0` input pricing in `/api/pricing`.

### Best Picks on Sokaris

| Role | Model ID | Group | Input / 1M | Output / 1M | vs. OpenRouter |
| --- | --- | --- | --- | --- | --- |
| **Orchestrator** | `claude-sonnet-5-5` | `Claude-eco` / `海外模型组` | $2.00 | $10.00 | Same list price as OR |
| **Orchestrator (CN)** | `qwen3.8-max` | `国内模型组` | $1.71 | $5.14 | Cheaper than OR ($2.00 / $6.00) |
| **Resident (best prose)** | `claude-haiku-5-5` | `Claude-eco` / `海外模型组` | $0.10 | $0.50 | Same list price as OR |
| **Resident (best prose)** | `gpt-6-luna` | `Gpt-eco` / `海外模型组` | $0.10 | $0.50 | Same list price as OR |
| **Resident (CN fast)** | `qwen3.8-flash` | `国内模型组` | $0.114 | $0.386 | Cheaper than OR ($0.15 / $0.47) |
| **Resident (CN mid)** | `qwen3.7-plus` | `国内模型组` | $0.286 | $1.143 | Cheaper than OR ($0.32 / $1.28) |

---

## Recommended Pairings & `.env` Switching

### Phase 0 · Free Prototyping (NVIDIA Build, live-verified)

```ini
EDDY_LLM_MODE=nvidia
EDDY_LLM_MODEL=nvidia/nemotron-3.5-super-vl-120b-a12b
EDDY_ORCHESTRATOR_PROVIDER=nvidia
EDDY_ORCHESTRATOR_MODEL=thinkingmachines/inkling-2-small
```

Backup / Spark-parity alternative (note thinking models need `max_tokens >= 512`): `EDDY_ORCHESTRATOR_MODEL=qwen/qwen4-35b-a3b` + `EDDY_LLM_MODEL=thinkingmachines/inkling-2-mini` (or `nvidia/nemotron-3.5-lightning-30b-a3b`).

### Phase 1 · Quality-First (Sokaris or OpenRouter)

```ini
EDDY_LLM_MODE=sokaris
EDDY_LLM_MODEL=claude-haiku-5-5
EDDY_ORCHESTRATOR_PROVIDER=sokaris
EDDY_ORCHESTRATOR_MODEL=claude-sonnet-5-5
```

*(On OpenRouter, use `anthropic/claude-haiku-5.5` and `anthropic/claude-sonnet-5.5`.)*

### Phase 1 · Lowest Burn Rate for Long Stress Tests (OpenRouter)

```ini
EDDY_LLM_MODE=openrouter
EDDY_LLM_MODEL=qwen/qwen4-35b-a3b
EDDY_ORCHESTRATOR_PROVIDER=openrouter
EDDY_ORCHESTRATOR_MODEL=deepseek/deepseek-v4-pro
```

### Quick Verification Commands

```powershell
# Probe connectivity and available models for any configured provider
.venv\Scripts\eddy probe-llm --provider nvidia
.venv\Scripts\eddy probe-llm --provider openrouter
.venv\Scripts\eddy probe-llm --provider sokaris

# Launch a cloud prototyping residency (explicitly opt into cloud_eligible)
.venv\Scripts\eddy launch `
  --question "Can a line be erased if others have learned to avoid it?" `
  --provider nvidia `
  --orchestrator-provider nvidia `
  --data-classification cloud_eligible `
  --steps 2
```
