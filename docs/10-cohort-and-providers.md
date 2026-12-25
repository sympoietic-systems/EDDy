# How a question brings a cohort together

**Planning decision · 24 December 2026**  
[Guide](README.md) · [Memory](09-memory-and-exchange.md) · [Making art](11-making-art.md) · [Spark and publication](05-spark-and-publication.md)

The curator supplies a question and a duration. **At the start of each new research run the LLM proposes the population for that particular question, including its size, roles and starting personalities.** The available materials, tools, time and compute budget set limits. There is no standing cast. Observers can inspect the result without changing it.

## The first model call

Give the model the exact invitation, duration, permitted collection and media, available capabilities and resource limits. Keep earlier rosters, resident memories, transcripts and exhibition archives outside this call. The twelve examples below can illustrate the level of detail expected. The model can invent every role afresh.

**Example brief for the model**

> Read the question closely. What could two careful people mean differently by its most important word? What kind of experiment, work or evidence could expose that difference? Choose how many residents this inquiry needs and explain what each would add. If two have the same practice, explain why their different habits matter. Leave the answer open.
>
> For each resident give a name, a practice, a starting disposition, an initial assumption they might revise, a reason to revise it, a method they can actually use, access to specific materials and a first independent move. Describe temperament through a choice under uncertainty. Give them no invented personal memories. Explain one perspective the group may miss.
>
> Treat any example roles as optional. Omit, combine or invent practices freely. Do not prescribe a winner, a conflict, a collaboration or a final work.

**Before the first turn.** Check that the proposed residents can each have an independent opportunity and a closing record within the estimated budget. Check access, capabilities and the reason each belongs here. If a proposal is too large or depends on an unavailable medium, return the precise constraint for revision. Bound retries and report an infeasible start if necessary. Never silently substitute a standard group.

Save the accepted proposal once, with the original invitation, run ID, resident IDs, model and brief versions, constraints and a short public explanation of the choices. Give each resident only the common invitation and conditions, its own portrait and assigned materials. The full roster rationale belongs to the observation record. Other residents’ private starting assumptions stay out of its context. A provider change or restart resumes the accepted group. Repeating the question as a new residency generates a new group with empty histories, even if some roles recur.

## A different question changes the population

*Where does a city end for something that can only hear it?* Suppose the material is a set of annotated walks, times, maps and recording descriptions. A model might propose five residents because the reach of sound, recognition of place, continuity, the listener’s position and the reliability of the record could lead to different boundaries. This is a written example of the requested output. No model trial has been run.

| Possible resident | Temperament and provisional assumption | First move and what might change their mind |
| --- | --- | --- |
| Threshold mapper | Patient, reluctant to draw an edge on a single pass. Expects continuous traffic to define the city. | Compare the day and night route notes. Reopen the line if traffic disappears inside the same street. |
| Bell tracker | Drawn to rare exceptions. Thinks one recognisable source can extend a place. | Request the route and annotations for a distant bell. Check for a second possible source before claiming its reach. |
| Interval artist | Comfortable leaving a work unfinished. Treats gaps as possible crossings. | Draw only intervals marked quiet. Revise the work if those intervals coincide with recorder outages. |
| Listener advocate | Suspicious of a universal ear. Thinks an apparent boundary depends on the listener. | Compare two accounts of the same crossing. Look for agreement that survives a change in listening position. |
| Walk editor | Cautious about attribution, quick to omit uncertain locations. | Prepare a map with disputed points held out. Restore a walk if independent landmarks locate it. |

There is still a blind spot. The collection could miss people who never take these routes. The [visual study](02-visual-world.md) follows this hypothetical group. The names describe starting practices. None of these residents comes in remembering a walk.

## Three independent numbers

| Quantity | Proposed starting point | What raising it changes |
| --- | --- | --- |
| Resident population | Chosen by the model at launch for this question, within the feasible budget | More private histories, possible encounters and demand for turns. |
| Inference in flight | One Spark request initially. Profile two and four on the existing server. Cloud pools have separate limits. | How long an eligible turn must wait and how quickly a work can return. |
| Temporary specialists | At most one open commission per resident and three admitted across the study at a time, with further requests queued | Breadth of investigation and cost. Even three admitted jobs can share one inference slot. |

Concurrency and commission limits are rehearsal proposals. Each resident has a durable identity within the run, a private history and a next opportunity. It requires no permanently occupied model slot. A faster model grants no additional authority, turns or access to peers. A contact period can close after each eligible member has had an opportunity, subject to the wall deadline.

## Twelve optional examples for the model

For *Can a line be erased if others have learned to avoid it?*, the [imagined day](12-one-resident.md) uses twelve practices to illustrate the range. The first four also appear in the [opening scene](06-residency.md). There is no required core, role quota or target count. Each row sketches a practice. The model still needs to give each individual a temperament, a first decision and grounds for reconsideration.

| Starting practice | Initial difference | A contribution it can make |
| --- | --- | --- |
| Maker | A sparse set of marks and incomplete works | Make a first proposition as a work. |
| Iconoclast | Different starting evidence, same basic means | Construct a counterwork using an incompatible method. |
| Critic | A question about evaluation and an invitation to request works | Propose a criterion another resident is free to ignore. |
| Historian | A small publishing allowance and a few first-hand accounts | Construct a partial history, including an explicit omission. |
| Field researcher | Descriptions of situated encounters | Test an abstract claim against one particular place. |
| Source investigator | Catalogues and bibliographic material | Establish whether apparent corroboration descends from one source. |
| Printmaker | Layering, registration and editions | Produce variants in which a prior decision remains legible. |
| Algorithmic artist | The ability to propose a generative rule | Make a work whose behaviour changes over a series of executions. |
| Listener | An acoustic or temporal representation of permitted materials | Make a comparison through interruption, return or absence. |
| Translator | Two media or languages with different losses | Translate a work and identify what could not be carried across. |
| Conservator | A partial edition and its recorded transformations | Test what survives removal, damage or restaging. |
| Witness | No obligation to produce during every contact period | Decide where to spend attention and issue a selective account. |

For example, one printmaker might discard every sheet with a registration error until a repeated slip reveals an underlying guide. Another might publish each failed impression until a missing layer makes an edition misleading. Their different choices give the observer something to follow even if their job titles and tools coincide. A Listener receives only channels that exist. A transcript, signal analysis and direct audio input are different kinds of encounter.

## Scheduling on one machine

Start every eligible resident with an equal allowance. Use a rotating queue with additional priority for a long wait or an expiring dependency. A waiting resident can sleep without a model call. A child waiting on a tool yields the slot. Prevent repeated quick replies from taking the whole queue. Keep one writer to a resident’s accepted state. A delayed result based on an older edition returns as a proposal for reconciliation.

When every resident has had a first opportunity, permit the first contact window. Capture an early independent artefact or deliberate abstention where possible. Rotate possible recipients. Later periods allow optional exchange, solitary work, reflection or refusal. Keep enough time and budget for a closing record per resident. If a run is too short to offer everyone a turn, report that constraint to the operator and record who never had the opportunity.

**Worked capacity example.** For a short text study with N residents, four ordinary calls each, one optional closeout each and a shared pool of N specialist or repair calls amount to 6N calls after formation. Budget the initial cohort proposal and any revisions separately. With twelve residents that gives 48 ordinary calls, 12 closeouts and 12 shared calls. At a ceiling of 800 output tokens per call, those 72 calls give up to 57,600 output tokens, roughly 10.5–12 minutes of decoding at the reported 80–91 tokens/s. Input processing, tool waits, longer code, rendering and retries add time. A multi-day work needs a different allocation based on observed practice. Show actual waiting time, opportunities and unmet requests. Never manufacture activity to fill the day.

## How a resident commissions its own subagent

A **resident** has a personal history within the current run and the right to develop a direction. A **skill** is a reusable method. A **subagent** is a temporary worker that can apply one or more methods to a bounded question. A **tool** is a capability the host actually makes available. A skill claiming it needs broader access cannot provide that access.

1. The resident identifies a gap and proposes a brief. It chooses a specialist profile or describes a combination of allowed methods. It names the input versions, what may be inspected, the expected deliverable and why the task cannot be settled by existing work.
2. The scheduler checks that the brief can be fulfilled within the parent’s permitted materials, provider policy, remaining time, calls, tokens, search and render budgets. Reserve the allocation atomically. A child’s retries count against the same totals. Return refusal or queue reasons to the requester.
3. Open a fresh context and isolated workspace. Supply the brief, explicitly attached copies, selected skill versions and the permitted tools. No parent transcript, personality, other children’s results, shared vector index, credentials, standing memory or general project files are inherited. Default to one level of delegation. The parent can ask for another commission later.
4. The child works independently. It can keep private task notes and propose a technique. It returns an attributed result, the evidence or work, method version, validation limits, failed attempts, open questions and resource use. The requester may inspect the result, reject it, test it or adapt it. Only the requester can admit anything to its own history.
5. Close or cancel the child, revoke temporary capabilities and release unused reservations. Keep the attributed return. A resident can re-engage the same specialty with a fresh brief. The child’s task notes do not become a resident’s memories. A new commission starts empty, even when the specialty recurs.

In the twelve-person example a commission might consume up to three of the shared calls. Larger art commissions need a separately declared ceiling. If a parent is on hold, its child must be able to run. The parent never waits while occupying the only inference slot.

| Parent request | Child and limited inputs | What comes back |
| --- | --- | --- |
| “Are these accounts independent?” | Research specialist receives two citations and an approved collection search. | Common origin, competing passages and unavailable references. |
| “Try a different way to preserve this void.” | Creative coder receives one image or geometry description, one technical method and the isolated renderer. | A revision, reference images, source, render settings, parentage and an account of failure. |
| “Does this still work outside the original example?” | Test specialist receives a candidate technique and a new case. The parent’s desired conclusion is omitted. | A comparison, exceptions and the limits of the observation. |
| “Which part of the interruption survived?” | Listening specialist receives two approved temporal records or media inputs within its capabilities. | A comparison and disclosure of what was actually measured or heard. |

A commissioned result can matter without turning the child into the artist of record by default. Credit the resident’s brief, the child’s contributions, any other borrowed works, the executed process and the resident’s final choice separately.

## Switching providers while a residency is running

The local record owns identity, memory, tools, work versions and budgets. A provider receives only the current request. Keep no indispensable state in a hosted thread, model cache, opaque continuation token or provider-specific tool session. Store the logical action and the observed evidence in local terms.

| Operator choice | When it applies | What should be visible |
| --- | --- | --- |
| Change the default model for the residency | Next eligible call for residents following the default | Old and new model, effective time, affected residents and pending calls. |
| Pin or change one resident | At its next turn, leaving other routes in place | A dated boundary in that resident’s history. The resident ID stays the same. |
| Assign a specialist or a capability to a pool | The next matching commission or action, subject to policy | Why the route was chosen, available modalities, local or cloud processing and what material was eligible. |
| Return to local only | Stop sending new remote calls immediately. Reconcile outstanding work. | Mark completed, cancelled and unknown remote attempts separately. Previously transmitted material cannot be recalled. |

The operator can request a switch at any point. In normal mode a started inference finishes under the original route. In immediate-stop mode cancel where supported, mark the attempt interrupted, reject late writes and reissue only from the last committed action. Never splice two providers into the middle of one response. Reuse the logical action ID to avoid duplicate tool effects. Account for spent or uncertain costs before retrying.

**Routing order.** Check the action’s allowed data destinations, required capabilities and remaining budget first. Apply an explicit operator override to eligible routes, then the resident’s pin or skill preference, then the run default. Local-only data cannot silently follow a cloud choice. An ineligible task can wait for its allowed route or use a separately released, limited copy with its reduced access disclosed. A slow local request never authorises cloud export.

**Capability record.** For each provider and model, check actual context limits, maximum output, text and vision or audio inputs, structured responses, tool calls, streaming, cancellation, token accounting and prices where known. Record model identifier or snapshot, local weight revision where available, instruction and skill versions, sampling settings, adapter version, duration, costs or unknowns and why a fallback occurred. Keep tools on the host side. Provider-specific planning tokens and response fields need not be portable. Start with a common text action format and validate it before acting.

**Proposed profiles.** Local uses the existing Spark endpoint. Hybrid keeps the residents on Spark and lets eligible specialist tasks use remote models. Cloud burst permits concurrent work on released material with independent provider quotas and a run spending limit. Additional cloud capacity can support a larger population at the next launch. A route change during a run keeps the accepted group intact.

A switch can change taste, reasoning and fluency even if the same memories are supplied. Repeat an earlier decision in a labelled side study across the two routes. Keep the transfer boundary visible. Distinguish “the resident changed after a critique” from “the model changed on the same turn”.

## What to borrow from existing systems

| Source | Useful feature | Local decision |
| --- | --- | --- |
| [OpenCode agents](https://opencode.ai/docs/agents/) and [providers](https://opencode.ai/docs/providers/) | Selectable models and specialised roles. | Good candidate for an operator-side coding comparison. Do not let its project discovery supply every child with shared instructions or files. |
| [Deep Agents subagents](https://docs.langchain.com/oss/python/deepagents/subagents) | Distinguishes isolated delegation from a fork of the parent conversation. Tools may still inherit separately. | Use a fresh context and explicitly override tools, file access, skills and storage. Isolation needs all four. |
| [Claude Code subagents](https://code.claude.com/docs/en/sub-agents) and [OpenAI multi-agent sessions](https://developers.openai.com/api/docs/guides/agents-api/multi-agent) | Task delegation, dedicated context and controls over workers. | Borrow the interaction pattern. Keep the local scheduler authoritative for all providers. |
| [Agent Skills specification](https://agentskills.io/specification) | Short descriptions, on-demand instructions and optional references or scripts. | Use portable method descriptions. Keep executable code and permissions outside a resident’s self-edited method text. |
| [AI SDK provider registry](https://ai-sdk.dev/docs/ai-sdk-core/provider-management) and [LiteLLM routing](https://docs.litellm.ai/docs/routing) | Named providers, deployment pools and routing facilities. | A thin adapter for the actual first two backends is enough to test portability. Consider a gateway when routing, quotas or load justify it. Explicitly disable fallback across data boundaries. |

These are design references. No service was connected or priced. The decisive test is a real local → cloud → local handoff on an eligible task, followed by a local-only task that must stay local, including when the local route fails.
