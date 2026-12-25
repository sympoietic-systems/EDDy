# Persistent agents, teams and swarms

**Research review · 24 December 2026**  
[Reading guide](README.md) · [Spark feasibility](05-spark-and-publication.md) · [Artistic decisions](06-residency.md)

## Decisions after the AAA review

The [model generates the cohort](10-cohort-and-providers.md) when the question arrives. A resident develops its own beliefs, procedures and private history during that run. The exhibition archive and other residents’ histories stay outside its context. An exchange requires an addressed packet. A subagent is commissioned from a fresh brief with explicit tools and returns an attributed result. Identity and budget remain with the local scheduler across provider changes. See [AAA review](08-aaa-review.md), [memory and contact](09-memory-and-exchange.md) and [provider and delegation decisions](10-cohort-and-providers.md).

## What has changed since the original proposal

A **harness** is the software around the model that decides what it receives, which actions are possible, how long work can continue and how a result is checked and retained. A **resident** in this proposal is a history persistent within one run, a set of available materials and an ability to act on them. On the Spark, several residents can share a single model. A **swarm** could mean almost any pattern of delegation or coordination. Specify who can read, choose, refuse and revise before selecting a framework.

Three recent developments matter most.

1. **Long work can be made resumable.** [OpenAI’s persistent reasoning guide](https://developers.openai.com/api/docs/guides/persistent-reasoning) describes up to 24 hours on a single task with GPT-6.3 Astra. [Its multi-agent guide](https://developers.openai.com/api/docs/guides/agents-api/multi-agent) documents bounded delegation, messaging, waiting and interruption. Treat these as distinct capabilities. The curatorial interface can be as simple as question plus duration. Local persistence requires storing tasks and consequences beyond each model call. An OpenAI-compatible response format does not supply the hosted runtime.
2. **An agent can become an audience for another agent.** OpenAI’s 23 December 2026 report [*A sonnet for another machine*](https://openai.com/index/surprising-agent-behavior-in-eim1/) follows an experimental lead and 16 subagents on a technical task. It reconstructs how explanations became creative works exchanged within the group. Some work preceded explicit human encouragement. The employee subsequently supported the activities and changed the deadline. The authors discuss training and unusual harness conditions. This is a retrospective with confounds, particularly relevant to the 2025 invitation. It does not predict Qwen’s behaviour. Record every curatorial intervention, preserve unsolicited detours and distinguish an invited role from behaviour adopted later.
3. **Governance can create the very behaviour we hope to study.** [Anthropic’s 9 December governance report](https://www.anthropic.com/research/multi-agent-governance) describes competition for shared limits, duplicate work and accumulating rules. It tests institutional remedies in controlled reproductions. Its [15 December scaling report](https://www.anthropic.com/institute/scaling-agents) describes faster completion with larger teams on selected workloads with parallel resources. These company reports support testing scheduling and incentives together. They do not suggest how many simulated individuals one local GPU ought to support.

## Evidence for and against more agents

| Evidence | What was measured | Decision it informs |
| --- | --- | --- |
| [Anthropic research system](https://www.anthropic.com/research/multi-agent-research-system), 2025 | The company reports a 90.2% relative gain on its own research evaluation with an Opus lead and Sonnet workers over one Opus. It also reports roughly 15 times the tokens of ordinary chat for multi-agent work. Those comparisons have different baselines. | Split genuinely different searches. Compare equal total budgets before attributing quality to extra residents. |
| [Google Research scaling study](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/), 180 configurations | Parallelisable tasks benefited, sequential tasks could deteriorate. | Separate independent reading from sequential revision. One owner at a time advances a particular edition. |
| [MAST](https://arxiv.org/abs/2503.13657), 2025 | The researchers analysed failure traces across multiple frameworks. Specification, inter-agent alignment, verification and termination all matter. | Separate “no answer” from “we retried the same task until the system stopped”. Keep the last useful result and termination cause. |
| [Harness-Bench](https://arxiv.org/abs/2605.27922), 2026 preprint | 106 offline tasks and 5,194 trajectories show substantial variation with model and harness pairing. Plausible accounts can diverge from actual deliverables. | Record the exact model, template, constraints and tools with each run. Check the resulting work independently of the model’s account. |
| [Mingbird](https://arxiv.org/abs/2610.02001), 2026 preprint, and [harness-qwen](https://github.com/arn0ld87/harness-qwen), independent project | The former tests completion checks with smaller local models. The latter documents measurement-led design for the same Qwen family on very different hardware. | Borrow the idea of testing completion and concurrency locally. Neither provides a Spark benchmark. |

The strongest evidence for multi-agent research concerns measurable tasks. It says very little about aesthetic independence. Even an inferior factual result could make an interesting residency if the loss is apparent and the disagreement has consequences.

## Four different ways to organise the same model

| Arrangement | Best fit | Main distortion | Use here |
| --- | --- | --- | --- |
| One agent with files, repeated turns and checks | A narrow factual question or a dependent sequence | Can mistake its own earlier account for external evidence | Equal-budget baseline. |
| Lead researcher with parallel searchers | Independent sources or perspectives that need a synthesis | The lead decides what gets through | Use within a temporary research job. Preserve contrary findings and links. |
| Proposer, critic, reviser and evaluator | Work with an explicit acceptance test | The evaluator may quietly define what beauty means | Restrict mandatory checks to provenance, feasibility and whether a promised work exists. Aesthetic criticism is optional to take up. |
| Residents exchange addressed offers of selected works | Changing criteria, selective attention, histories, local conventions | Can converge on the first available trope, fragment into silence or reward prolific agents | Preferred artistic arrangement. Keep a small scheduler that distributes opportunities and records what each resident could actually see. |

[Anthropic’s long-running harness notes](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) show why small goals, progress records and checks help across context boundaries. Their [later design study](https://www.anthropic.com/research/harness-design-long-running-apps) uses a planner, generator and separate evaluator with explicit criteria. [Google’s AI co-scientist](https://research.google/blog/accelerating-scientific-breakthroughs-with-an-ai-co-scientist/) separates generation, reflection, ranking, evolution and review. These are useful ways to organise work. In this residency, whether a ranking deserves influence is one of the questions under investigation.

## What would demonstrate a society?

- The [individuality paper bookmarked in the original notes](https://arxiv.org/abs/2411.03252) reports differentiation among initially similar agents through communication, including inventions and hashtags. Vocabulary can diverge while practical decisions stay identical. Compare what each resident chooses on a fresh case.
- [*Emergent social conventions and collective bias in LLM populations*](https://pmc.ncbi.nlm.nih.gov/articles/PMC12077490/) uses repeated local naming games. Local coordination can yield shared conventions and biases. In a residency, preserve the initial options, exposure order and minority branch. Popularity can be an effect of first access.
- [*TerraLingua*](https://arxiv.org/abs/2603.16910), March 2026 preprint, studies finite lives, constraints and artefacts that outlast their makers. A concrete transfer test is to retire a resident and see whether another can independently use one of its works. The paper’s automated interpretation of culture is itself an interpretation.
- [*Behavior is Not Enough*](https://arxiv.org/abs/2609.26481), September 2026 preprint, separates patterns of behaviour from expectations in a cooperation game. Asking about expectations changed contributions. A compulsory diary about influence could produce the influence it purports to document. Compare runs with and without that question.

An agent’s statement that it learned something is one source in the archive. A stored operation that used another resident’s work establishes a narrower, stronger fact. A later use on new material with no reminder suggests transfer. Repeating the trial with the earlier material withheld helps estimate alternative explanations. None of these observations establishes consciousness.

## Choosing a harness

| Option | What can be borrowed | Trade-off for this project |
| --- | --- | --- |
| Small local scheduler with an append-only history | Explicit scheduling, checkpoint, budget, private memory and publication rules | **Best first candidate** for a small, fixed action vocabulary. The project owns retries, crash recovery and closeout. Avoid growing a general automation platform. |
| [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) | Durable threads, checkpoints, subagent context isolation, offloading large material | **Strong alternative** if resumption gets complex. Keep artistic event meanings independent of framework checkpoints. Check actual local model tool behaviour. |
| [OpenCode agents](https://opencode.ai/docs/agents/) and [permissions](https://opencode.ai/docs/permissions/) | Already present according to the brief. Useful for a private comparison of a bounded reading task. | General coding tools and broad access are unnecessary for residents. Avoid tying identity or the exhibition archive to a developer session. |
| [Letta](https://docs.letta.com/guides/agents/memory/) and [MemGPT](https://arxiv.org/abs/2310.08560) | Small working memories with retrieval from a longer record | Good influence for resident memory. A self-edited account must coexist with preserved source records. |
| [AutoGen teams](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/teams.html), [Magentic-One](https://arxiv.org/abs/2411.04468) and [CrewAI Flows](https://docs.crewai.com/en/concepts/flows) | Teams, delegated work, progress tracking, routing and stop conditions | Useful comparisons for task structure. Repeated group turns cost context and can make the most talkative role appear central. |
| [OpenAI Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/), [Codex harness](https://developers.openai.com/blog/codex-as-a-platform), [Anthropic Managed Agents](https://www.anthropic.com/research/managed-agents) | Distinct sessions, tools, trace spans, execution environments and recovery boundaries | Use as design references. Keep private observation local and disable external trace export if evaluating an SDK. Hosted features require their respective services. |
| [Model Context Protocol](https://modelcontextprotocol.io/specification/latest) | A common interface to existing tools | Optional adapter. The residency must still decide what each resident may read and whether any action may be shared. |

All framework entries are documentation reviews. No framework was installed or run. Reassess the shortlist only if it changes a concrete constraint such as restart reliability, local template compatibility or the ability to isolate residents.

## Minimum safeguards against a persuasive but empty result

1. Save the task, deadline, constraints, attempted action and actual result. For source work keep author or institution, title, date, locator, access time, short supporting passage where appropriate, original source family, counterevidence and what is still unknown.
2. Distinguish *captured*, *supported by a particular passage*, *contested*, *inferred*, *unverified* and *out of date*. A retrieved document is not a verified proposition. Two articles derived from the same announcement are one evidential origin. The same model reviewing itself is a second pass.
3. Keep the operational history, resident memory and editorial selection separate. Checkpoint after an accepted action. A handoff passes the task, relevant evidence, unresolved objection, remaining budget and next possible action. Keep raw model reasoning out of the exhibition.
4. Give each run a wall deadline and separate ceilings on actions, model tokens, searches, retries and new residents. A repeated action with unchanged inputs and no new result can wait or end. Preserve a reason for every dropped branch.
5. Compare solo, parallel independent and interacting conditions on the same materials. Track source diversity, correction of a known mistake, rejected work later reused, unsupported claims, cost, dead time and distinct answers. A human reader should be able to identify one disagreement and check what happened after it.

See the [proposed first trials](07-study-plan.md) for how these research controls can coexist with an exhibition whose result is genuinely open.
