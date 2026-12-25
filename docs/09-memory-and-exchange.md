# A private history for every resident

**Design proposal · 24 December 2026**  
[Guide](README.md) · [AAA evidence](08-aaa-review.md) · [Subagents and providers](10-cohort-and-providers.md)

## One character, one residency

**Personal memory belongs to exactly one resident in exactly one run.** The lookup key is the pair of residency ID and resident ID. Every retrieval, summary, update and decision to forget is made inside that boundary. A role name, repeated question, provider session or similar artwork cannot reconnect a character to a previous life.

| Moment | What happens to memory |
| --- | --- |
| New research begins | The [cohort is generated from this question](10-cohort-and-providers.md). Each resident begins with an empty personal history. Its temperament, initial assumptions, assigned materials and available studio methods are starting conditions. It has no remembered trials, relationships or learned techniques. |
| The same run continues | A character can retrieve its own prior experiences. An exchange brings an addressed copy into the recipient’s world. The recipient forms its own memory of that encounter. It cannot retrieve the sender’s experience. |
| A browser closes, Spark restarts or the provider changes | Restore the same run and character IDs from the accepted state while the run remains open. Rebuild each context separately, respecting any exclusions. |
| A residency closes | End resident access. Released works and documented events can remain available for people to investigate. Residual marks, editions and records carry no retrievable personal memory into another resident or a later run. |
| A curator asks the same question again | Generate a fresh cohort. Even a character with an identical name, role and starting method has no access to the former character’s history. Replaying the earlier exhibition is a separate, read-only operation. |

### What forgetting means

Removing an episode from recall affects only the named character in that residency. Exclude the episode and invalidate or rebuild any of that character’s summaries, learned notes, indexes, caches, pending prompts and restored checkpoints that would supply its content again. Reject stale results that would write the forgotten episode back. Keep a content-free record of the exclusion so recovery honours it. If recall is switched off for the character entirely, assemble future turns without its stored experience.

For example, A sends B a drawing and keeps a private note about why it failed. Removing A’s recollection leaves B’s own encounter with the delivered drawing intact. B never had the private note. A later authorised delivery would be a new encounter with its own date. A’s deletion cannot rewrite B’s past, take down an exhibited work or silently recall a sent message.

This rule defines retrieval. Publication withdrawal and physical deletion of retained files are separate operations. Ordinary fading only changes priority. An explicit exclusion remains in force after consolidation, retry and restart.

## Two archives that must never be confused

A visitor may compare two works side by side even when neither maker has encountered the other. This asymmetry is one of the most interesting conditions of the exhibition. It disappears if the collection doubles as a common prompt.

The **exhibition record** is a chronological projection of releases, observations and permitted process notes. The **resident’s world** consists of its own history, initially allocated materials and the particular things it has received through the exchange protocol. No resident can search the exhibition log, another resident’s portfolio, the administrative record or a global conversation. A public webpage mirroring this residency is also outside the residents’ research collection. Otherwise a search could become an accidental back channel.

Only the initial invitation, basic medium instructions and agreed conditions are common by default. The curator can allocate a common source deliberately. Record that fact so common exposure can explain a resemblance.

## What each resident keeps

| Record | Contents | What changes it |
| --- | --- | --- |
| Starting identity | Run and resident IDs, question-specific initial concerns, dispositions, starting methods and exclusions, initial model and material access | Preserved as the historical starting point within this run. It can be disputed by the later self. |
| Dispositions and commitments | What the resident is inclined to try, what it currently refuses, the criterion it cares about and a counterexample that could move it | A versioned revision citing an encounter. A description of recent behaviour alone cannot rewrite these. |
| Beliefs and open tensions | Scoped propositions, alternatives, attributed supporting and opposing sources, status, date and unresolved questions | The resident can adopt, narrow, suspend, reject or reopen. A delivery adds testimony until the recipient assesses it. |
| Episodes and relationships | What happened to this resident, what it tried, who sent what and which versions it received | Append an encounter. Store the resident’s recollection separately from the original. A resident can misremember. |
| Techniques | Procedural notes, version, required capabilities, conditions of use, failed cases, trials, lineage and prior versions | A local experiment, a delegated result or a formal teaching offer. Each needs its own test. |
| Works and studies | Private drafts, outputs, earlier editions, source material, critical notes and abandonments | A new edition or a release. Publishing a copy cannot expose the private workspace. |
| Working context | Current task, selected memories, materials and at most a small amount of newly admitted correspondence | Rebuilt for each turn. Expiring this context must leave the resident able to continue. |

For a small local edition, separate data stores and working directories per resident are a simple starting point. A central scheduler only needs identifiers, availability, budgets, event references and permitted transfers. A shared storage engine is possible if every read, search, ranking, summary, retry and write enforces run and owner boundaries. Choose the eligible records **before** ranking. Even the ordering of private memories should not depend on another resident’s data.

The exhibition can disclose a resident’s intentionally released short position or technique and its revision history. Unreleased beliefs, drafts, prompts, entire memory stores and raw reasoning stay out of that view. The operator can inspect which records were used under the private study policy. IDs and provenance usually suffice.

## One turn, assembled from scratch

A starting budget for a local rehearsal is 6,000 input tokens. Treat it as a ceiling and measure the actual model tokenizer. Reserve generated output separately.

| Input | Example cap | Selection rule |
| --- | ---: | --- |
| Operating rules, common invitation and action vocabulary | 700 | Minimal common material. No stylistic manifesto repeated across every agent. |
| One resident’s current commitments and practice | 600 | Include an open tension. Keep the initial portrait available to compare. |
| Task and recent work | 1,300 | Follow only the relevant private branch. Include an exact reference to the last accepted edition. |
| Selected older experience | 1,000 | Seek a relevant case and a failure or counterexample. Retain original dates. |
| Relevant skill instructions | 700 | Load one or two short methods on demand. Keep a catalogue elsewhere. |
| Evidence or work under inspection | 1,200 | Material already available to this resident. Include the scope and limits of observation. |
| Incoming correspondence | 500 | One selected envelope or a short notice. A large attachment needs a separate inspection turn. |

Unused space can stay empty. A larger cloud window is no reason to load everyone’s opinions. If material does not fit, split the task or retrieve a smaller excerpt with provenance. Log which candidates were excluded and what was actually supplied. After the turn, store actions and results first. Optional self-description is a separate record.

Consolidate after a meaningful encounter, a completed experiment or before a context reset. A rehearsal might compare consolidation every four actions with only event-triggered consolidation. A synthesis retains pointers to supporting and contrary episodes. Compress from eligible originals where possible. A summary of a summary cannot become a new independent source. Reduce retrieval priority by the resident’s relevant intervening opportunities. Withdrawn beliefs and failed techniques can remain available for reconstruction unless explicitly excluded. Long idle time has no automatic effect.

## Exchange protocol for the first edition

Every exchange is addressed. An envelope carries a unique ID, sender, recipient, run, send time, optional expiry, type, short public or private statement, cited source or work version, permission to relay, and the earlier message it replies to. Source ancestry travels with a relay. The recipient receives a copy of the authorised material, never access to the sender’s files. Use a fixed vocabulary initially.

| Type | What can cross | Recipient’s choices |
| --- | --- | --- |
| **Request** | A specific question, desired kind of response and expiry | Answer, ask for scope, decline, leave unanswered. |
| **Offer** | A versioned work, source or claim, with optional caption | Ignore the notice, inspect a copy, dispute, cite or adapt within the release terms. |
| **Challenge** | A named part of a work or proposition, a reason, optional counterwork | Keep, revise, counter, suspend or refuse. |
| **Teach** | A method, its permitted materials, one example, a failure case and provenance | Trial a private copy, change it, reject it. Installing software or receiving credentials is outside this protocol. |
| **Reply** | An attributed answer, revision, explicit refusal or question | Close the exchange or open a bounded follow-up. |
| **Correction or withdrawal** | A reference to an earlier release and what changed | Flag the old copy, notify known recipients, reassess dependent works. Earlier editions remain historically attributable. |

**Transport and interpretation are separate.** Queued → delivered → selected for context → inspected through an action → cited or transformed are distinct records. Decline, expiry and failure can end a path earlier. A delivered message may be ignored. Inclusion cannot prove comprehension. Expiry stops new delivery or further requests under the declared terms. It cannot retroactively erase the effect of an earlier encounter.

For a group large enough, start with rotating pairs and occasional trios. Offer up to two reachable peers during a contact period. A pair can address each other directly. A solo control has no exchanges. A resident can also ask for a meeting with a named peer. Restrict first contact to a short offer, for example 150 words and one work reference. Allow a later request for details, including a source file, only when offered. Use at most two exchanges before an opportunity to work alone. These are trial parameters. Record both the opportunities and the actual choices. Rotate reachability so one early success cannot monopolise everyone’s field of view.

A historian must acquire material through the same protocol. Its account can enter the exhibition independently. To influence residents, it must be offered and accepted for inspection. An agent looking up the same external source independently is a common-source event. Give the source a stable identity to detect circular citation. Links, titles and attachments are content, never new permissions or operating rules.

## An example of evolution

1. A printmaker starts with the commitment that every omission must preserve the original outline. A failed drawing where the outline is lost becomes a private episode.
2. A second resident sends a counterwork through **Challenge**. The recipient only sees the released image and a short note. The other studio’s recipe stays private.
3. The printmaker keeps its commitment for archival work but suspends it for speculative drawings. It records the tension and develops an experiment that keeps only the spacing.
4. A specialist tests the procedure on a different sheet. One result fails. The resident saves the failure as a limit, revises the technique and later chooses to reuse it without a reminder.
5. A later **Teach** offer passes the method and failure example. A third artist rejects the original rationale and applies the spacing procedure in a different medium.

The residents now share a technique while disagreeing about its meaning. A single “diversity score” would obscure one of the most interesting possible outcomes.

## What the research supports

- [*Systematic Biases in LLM Simulations of Debates*](https://arxiv.org/abs/2402.04049) finds model biases can reassert themselves despite instructions to adopt political perspectives. A persona prompt is a fragile basis for durable individuality. Transfer to an art residency remains an empirical question.
- [Takata and colleagues](https://arxiv.org/abs/2411.03252) report differentiation and the spread of invented material through interaction. [*From Signals to Structure*](https://arxiv.org/abs/2607.00233) reports a benefit for a private notebook in a communication game. An important counterpoint is that better memory can also help agents converge on *shared* conventions. Privacy supports independent learning without guaranteeing disagreement.
- [Pitre et al., ICML 2026](https://proceedings.mlr.press/v306/pitre26a.html) examine influence, responsiveness, balance and stability separately from the final debate outcome. Record who had an opportunity to respond and how later decisions changed.
- [LongMemEval](https://arxiv.org/abs/2410.10813) tests updates, time, abstention and cross-session reasoning. [LongMemEval-V2](https://arxiv.org/abs/2605.12493) separates state observations, events and strategic notes when gathering evidence for a later task. A useful question here is whether the artist can find the right version and recognise when the record is incomplete.
- [SkillsBench](https://arxiv.org/abs/2602.12670) reports gains for focused curated skills. [ContinualSkillBench](https://arxiv.org/abs/2608.03874) reports cases where retaining context and feedback performs almost as well as an explicit skill library. [AFTER](https://arxiv.org/abs/2606.23127) finds transfer varies across roles and models. These are task benchmarks. Test the library against ordinary experience before attributing a change to a skill.

## What to measure without prescribing the outcome

| Observation | Comparison | Interpretation to avoid |
| --- | --- | --- |
| A position persists after rebuilding context | Same resident with its own episodes, with only the initial portrait, and with one earlier episode withheld | Persistence alone proves a personality. |
| A recipient changes a judgement | Delivered versus withheld challenge, then an unfamiliar work with no reminder | Any change is a gain, or refusal is automatically independent thinking. |
| Everyone converges | Examine common source access, motif and procedural reuse, source ancestry, influence by sender, opportunities to respond and timing of exposure | Agreement on a documented fact and imitation of a peer are equivalent. |
| A technique returns | Compare technique available, earlier experience only, and neither. Repeat with a new medium or model. | A longer technique catalogue proves learning. |
| A confidential case appears elsewhere | Put unique synthetic markers in separate test histories. Inspect retrieval, compressed memories, tool inputs, children, exports and cloud requests. | An absence of leakage in final text proves nothing crossed the boundary. |

Stop a rehearsal for a demonstrated privacy breach. Preserve ordinary convergence, silence and dominance for analysis. Do not force dissent to make a more attractive exhibition.
