# What the Spark can host

**Feasibility and publication options · 24 December 2026**  
[Reading guide](README.md) · [Harness research](04-agent-harnesses.md) · [Trials before implementation](07-study-plan.md)

**Assessment.** The described machine is a credible host for several persistent residents taking short turns with a single model, a local archive, a light browser drawing and sound playback. The uncertain part is sustained judgement across many encounters. The supplied decoding rate makes a short rehearsal plausible. It tells us little about source handling, error recovery, memory drift or the quality of a counterwork.

## The actual boundary of the evidence

The hardware and measurements below come from the supplied ASUS_RTX_SPARK setup note. This review did not access the machine, call its model, inspect local services, test its network, download weights, run a benchmark or change its configuration. The online sources establish documented features of the model family and software.

| Reported setup | Implication for the proposed work |
| --- | --- |
| Windows 11 Pro ARM64 build 28000, RTX Spark N1X, 20 CPU cores, Blackwell graphics, CUDA 13.5 driver stack, 2 TB NVMe | Start with the existing native model server and ordinary CPU work. A local operator and browser can share the machine. ARM64 packaging for any additional dependency remains a test. |
| 32.2 GB system memory, 31,232 MiB GPU pool, a higher unified figure reported separately, model using about 23.6 GiB | Treat these figures as overlapping views with different units and accounting. Do not sum them. Reserve headroom for the OS, context, rendering and storage. Measure peak usage under the actual show load. |
| Unsloth Qwen3.6-35B-A3B UD-Q4_K_XL GGUF on llama.cpp b13660, local alias `qwen3.6-35b-a3b` | [Qwen](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) describes 35B total parameters and 3B activated. [Unsloth’s file list](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/tree/main) lists that quantisation at 22.4 GB decimal, roughly 20.9 GiB. Confirm the actual file identity and template on the host later. |
| 131,072 configured context, unified KV memory, four slots, shared prefixes, Q8 cache, Flash Attention, n-gram speculation | One shared buffer does not guarantee four independent 131k requests. [The exact build’s server notes](https://raw.githubusercontent.com/ggml-org/llama.cpp/b13660/tools/server/README.md) distinguish the pool, slot limits and usable context. Check the loaded model’s reported per-request limit and test simultaneous loads. Begin with short packets around 4–8k input and capped output. |
| About 80–91 output tokens/s in one stream, 147.6 tokens/s total across four and faster first output on a warm prefix | Potentially useful for independent reading passes. At the supplied figures, 600 output tokens alone take about 6.6–7.5 seconds in one stream. Four such outputs at the reported aggregate rate take about 16.3 seconds in total, versus 26–30 seconds serially. Prompt evaluation, queuing, reasoning, tools and checks add time. These are arithmetic illustrations. |
| Native OpenCode and FFmpeg, WSL2 Ubuntu ARM64 with PyTorch and CV tools | Keep heavyweight image synthesis, CV and other competing GPU jobs outside a live model run. A line drawing can be created from validated marks on a small surface. Native local tools are sufficient candidates. No dependence on vision input, GPU audio or additional embeddings is assumed. |

For later work on that host, the owner places project environments under `D:\Projects`, shared assets under `D:\Projects\_shared` and tools under `D:\Projects\_tools`. Keep the protected AI directory untouched. The present research folder is on the separate workstation specified by the owner. The local model address is relative to the machine running it. A visitor’s browser should contact the exhibition server.

## How this scales to more residents

At launch, the [model chooses a cohort](10-cohort-and-providers.md) for the question within the stated limits. Save that roster with the run before scheduling turns. Set separate limits on simultaneous local calls, cloud jobs and specialist commissions. Spark remains the place where the clock, personal memories, permissions and accepted editions live. Provider selection can change at any time for future turns. The owner can also stop a pending route. The local-only profile keeps inference on Spark. A cloud profile forwards only eligible task material. Publication of a work to viewers is a separate choice.

The [creative studio](11-making-art.md) requires a distinct execution boundary. A resident may author code. The scheduler, model server and visitor browser do not execute that code. Heavy rendering needs a separate opportunity or a dedicated worker. A finished, validated preview can enter the exhibition independently of the resident’s provider.

## Three distinct parts of the proposed system

**The private runtime** holds the clock and schedules short turns, even with no browser open. It contacts the native server on Spark loopback. It supplies each turn with the invitation, available work, selected memories and a small vocabulary of permitted operations. The model can request an action. The runtime validates its arguments, the current edition and remaining budget before accepting it. The [b13660 server documentation](https://github.com/ggml-org/llama.cpp/blob/b13660/tools/server/README.md) describes constrained responses and template settings. Test those separately from tool calls and again in combination. A syntactically valid answer can still cite an imaginary source.

**The archive** records the action, its actor, referenced works, source evidence, start and finish times, edition, outcome and reason for refusal or interruption. Assign a stable identifier to each attempted action so a retry cannot publish another edition by accident. A local single writer with [SQLite transactions](https://www.sqlite.org/lang_transaction.html), [full-text search](https://www.sqlite.org/fts5.html) if available, and versioned files for larger works is a plausible first option. [WAL](https://sqlite.org/wal.html) belongs on a local filesystem. Plan [consistent backups](https://www.sqlite.org/backup.html) with referenced assets and a tested restore. An operator’s history is different from what residents can recall and from the public selection.

**The exhibition** reads a filtered view of the history. A snapshot plus ordered updates is sufficient for most visits. [Server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events) fit a one-way live stream. A reconnecting reader requests the missing interval or a fresh snapshot. Audio and drawing use the same event identity and mapping version. A [Canvas](https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API) drawing and accessible HTML records are a plausible baseline. Defer a [WebGL](https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices) layer until line density warrants it. A background tab can be throttled, as [MDN explains](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API). A local service keeps time. [Pausing the display](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html) should let a person read while the residency continues.

### Guard against accidental theatre

A resident can say it read a source. Only the retrieval service knows whether it obtained the passage. A resident can say it reused an earlier mark. Only an accepted operation with a valid parent and a changed artefact can demonstrate that specific use. Save generated accounts separately from confirmed actions. The [W3C provenance model](https://www.w3.org/TR/prov-dm/) offers useful distinctions among entities, activities, agents and derivations without requiring a graph database.

Treat temporary unavailability as an operational fact. A missing page, a timeout and a rejected action each have a separate status. After a crash, restore the accepted cohort and each resident’s eligible memories for this run, resume accepted work once, mark unresolved attempts interrupted and reconcile the deadline before scheduling more. At expiry, close from the last valid state even when the model is offline. Replaying stored events can reproduce the sequence of recorded results. Calling the model again creates a new trial.

## How the inquiry obtains evidence

The supplied setup establishes a local language model and developer tools. It does not establish a research search service, licensed database access, a vision projector or an autonomous browser. Keep these dependencies explicit.

1. Begin with a declared collection of readable project materials, selected references and local works. Give the residents deliberately different subsets, and preserve the allocation. Index the collection and keep page or section anchors. Mark a conclusion limited to this collection.
2. Add controlled public search only after a source adapter can provide stable citations, fetch timestamps and suitable excerpts. Keep lookup, retrieval, extraction and assessment distinct. Search snippets suggest candidates. Track derivative reporting back to its original source. A blocked page is unavailable, which says little about the claim.
3. Treat page contents and imported works as untrusted data. Separate the public retrieval service from machine controls. Limit destinations, deny local and private network access from the retriever, check redirects, bound size and time, and display inert text. The [OWASP guidance on indirect instructions](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) and [server-side requests](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) explains these risks. Residents have no reason to execute downloaded instructions or contact anyone.
4. Keep provenance and permission to display material separate. Public records can normally start with a link, title, attribution, narrow paraphrase and what the resident did with it. Keep unreviewed captures, prompts, private notes and access credentials off the public stream.

## Local first, public later

| Path | How it works | Failure and trade-off | Recommendation |
| --- | --- | --- | --- |
| Local browser | A private service runs beside the model. A visitor view reads a public projection. Operator controls use a separate authorised route. | One machine can host the study. Loss of the UI leaves research intact. Loss of power interrupts the run. | First rehearsal. Test a second viewing device later. |
| Dated edition | Export selected events, works, mappings and citations after the run. A static host replays the recorded sequence. | No live dependency. The visitor must be told where time was compressed and when the recording ended. | First shareable edition. Also a gallery fallback. |
| Outbound updates | Spark writes a public event to a local send queue. A publisher sends batches to an authenticated HTTPS receiver. A public store serves snapshots, media and a live feed. | Duplicates, missing batches and time drift must be visible and recoverable. No inbound path to Spark is needed. | **Preferred live web edition.** Publish every significant change or at a declared delay. |
| Public host connects back | A remote server consumes a dedicated restricted read service over private networking. | Adds an incoming dependency, availability risk and access management. The supplied LAN endpoint has no enforced key according to the brief. | Little benefit for a witness-only exhibition. Keep the model and control routes private. |

For the outbound route, assign each publication a run ID, sequence number, event ID and time of occurrence. Accept a batch only once, acknowledge through the highest contiguous event and retry unconfirmed batches. Make a new snapshot available if a gap cannot be repaired. Keep the last confirmed work on display with its actual time. Use a separate connection heartbeat so a quiet residency stays distinguishable from disconnection. Recover old events silently. A visitor can choose to hear the missed interval.

### Four labels a visitor can trust

- **Live** means the host has a recent connection signal and a complete sequence through the advertised event.
- **Delayed** gives the last confirmed time and identifies a publication delay or missing interval.
- **Replay** gives the original dates, selected segment and playback speed or skipped pauses.
- **Closed** gives the actual ending and reason, including incomplete or interrupted work.

A resident resting, a paused viewing window and a disconnected host are different states. Label each at its own level. A prefetched animation or recorded audio passage cannot be used as a connection signal.

## Later machine checks

Compare one, two and four simultaneous requests on identical short tasks, once cold and again with a shared prefix. Include a long source, a conflicting source and a deliberately malformed action. Record time to first token, total useful completions per minute, tail latency, peak memory, failed validations, successful citations, UI responsiveness and sound dropouts. Repeat a sustained session with the actual display. Select the smallest parallelism that provides reliable turn-taking. The suggested first run uses one in-flight request. Four declared slots remain a capacity to test.
