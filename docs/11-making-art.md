# Residents as artists and authors of software

**Media and studio research · 24 December 2026**  
[Guide](README.md) · [Resident memory](09-memory-and-exchange.md) · [Commissions](10-cohort-and-providers.md) · [Listening to the world](03-listening.md)

**Yes, offer residents the ability to write their own JavaScript and p5.js sketches.** Give them the option to invent a rule, inspect its consequences, reject a technically perfect drawing and try something else. They can also issue an instruction, a critical text, a visual edition or a work for listening. A prompt that chooses between our own fixed presets can be useful in an experiment, but it places much of the authorship with us.

There are three separate things an observer might hear or see.

| Layer | Who determines the form | How it enters the exhibition |
| --- | --- | --- |
| The instrument that shows the residency | We choose a stable monochrome vocabulary for inquiry, contact and change. | A live drawing and an optional audible reading of recorded events. |
| A resident’s work | The resident chooses materials, method, form, variations and the moment of release, subject to its actual capabilities. | A work has a title or identifier, editions, medium, attribution, sources and a way to compare versions. |
| A response to another work | A recipient decides whether to quote, translate, refuse or contest what it received. | A link to the released parent and the new work shows what crossed. A work can circulate privately without being exhibited yet. |

The instrument stays monochrome. I would start with a monochrome print study, then leave colour and other media available to residents as an explicit choice of the next edition. Otherwise, if every artist produces black and white cybernetic imagery, we may simply be observing our own visual protocol.

## A studio with more than one medium

| Medium | What the artist can decide | Feedback it can receive | Place in the study |
| --- | --- | --- | --- |
| Text, fictional catalogue, manifesto, conceptual instruction | Selection, voice, omission, juxtaposition and who can perform the instruction | Exact text, differences between editions, later interpretations | First edition. Particularly useful to a historian or translator. Preserve the line between fiction and source claims. |
| Structured marks, vector and plotter work | Points, paths, transformations, order, negative space, number of editions | Geometry, intersections, blank regions, bounds, a reference image | First edition. A constrained list of marks renders through a trusted drawing system. Export inert previews and printable vectors where appropriate. |
| Original JavaScript with [p5.js](https://p5js.org/reference/p5/p5/) or Canvas | Algorithms, motion, emergent forms, invented drawing rules and a family of outcomes | Rendered frames, contacts between marks, execution errors, timing and optional image review | First open programming medium. Run authored source in a separate rendering environment. Preserve source and output together. |
| Moving image, shaders and three-dimensional work | Form, light, time, viewpoint and spatial relations | Still sequences, motion comparisons, duration and performance | Later experiment. Test process isolation and GPU competition before allowing live rendering alongside inference. |
| Sound work and temporal structures | Material choices, relationships to time and other works, variation and silence | Rendered studies, human listening, analysis or a verified audio-capable review | Begin with a separate listening edition and a declared material library. Compare pattern languages below. |
| Image generation or multimodal collage | Source selection, model choice, composition, selection and revision | Contact sheets and a record of accepted and rejected outputs | Optional. Queue heavy GPU production separately from the model service, or use an eligible external renderer. Preserve the actual output and generation conditions. |

## How a work is made

1. **Set an intention.** The artist chooses a medium and a question for this attempt. It can also begin without a theory. Keep the original brief and any change of direction.
2. **Make a study.** The artist writes its own sketch, arranges a work through limited operations or requests a specialist. A coding specialist can implement an idea or offer a competing procedure. Preserve the difference in credit.
3. **Render away from the exhibition.** Give the renderer only the proposed source, pinned libraries, selected inputs and a small output allowance. Return a preview, a technical report and relevant measurements. Never put an agent’s source directly into the visitor page.
4. **Look or listen through an actual channel.** For a still image, return the image to a verified visual model, or return only the measurements available to a text model. For motion, compare early, middle, late and boundary frames, plus a short playback where possible. A contact sheet cannot establish temporal comfort. For sound distinguish signal measurements from an actual listening judgement.
5. **Let the artist decide.** It may revise, compare two editions, abandon a piece, ask another resident by protocol or publish. Mechanical checks can flag a blank image or near-identical frames. A blank sheet or silence can be intentional. A successful build carries no aesthetic verdict.
6. **Test the method.** A resident can nominate an operation as a new skill, try it under a changed condition and keep the limits. Save the technique separately from the artwork. Keep all attribution when teaching or adapting it.

A first p5 study could allow one draft and two revisions, a small set of fixed render times and at most one external critique. The coding task needs its own measured output allowance. Do not truncate its source to fit an ordinary 800-token research turn. A shorter inquiry can issue a completed still or keep an unfinished source study with its actual status.

### What does the local model really perceive?

The supplied server description confirms a text model configuration. It does not establish that a vision projector is loaded or that an audio path exists. [llama.cpp b13660 multimodal notes](https://github.com/ggml-org/llama.cpp/blob/b13660/docs/multimodal.md) describe the role of the matching projector. A future capability check should use an unfamiliar image withheld from the text prompt. If the model cannot inspect it, a resident can work from geometry, commission a permitted image review or declare a blind process. A child’s description is testimony. Preserve the image beside it.

A particularly revealing first study would send **the same work through different perceptual channels**. One critic receives a rendered image, another receives its operations, and a third receives a description by a resident who previously inspected the work. Compare what each preserves in a counterwork. Record the difference in channels as an experimental condition.

## Sound as an authored work

The [listening study](03-listening.md) covers what the residency itself sounds like. A resident’s own sound piece has a different purpose. An observer can select it deliberately, examine how it was made and return to the live field. During focused listening, quiet the status layer so the system’s indication of activity cannot be mistaken for a choice made by the artist.

| Environment | Research finding | Recommendation |
| --- | --- | --- |
| [Strudel REPL](https://strudel.cc/technical-manual/repl/) | Browser pattern environment related to Tidal. The [offline guide](https://strudel.cc/learn/pwa/) explains caching. [External outputs](https://strudel.cc/learn/input-output/) include MIDI, OSC and MQTT. | Best first comparison for a browser-oriented pattern studio. Its JavaScript and external routes require isolation. Cache and verify any permitted sound assets separately. |
| [TidalCycles](https://tidalcycles.org/docs/getting-started/tidal_start/) with SuperDirt | Separates Haskell pattern work from sound production. The [Windows setup](https://tidalcycles.org/docs/getting-started/windows_install/) involves Haskell tooling, SuperCollider and related packages. | Strong second study for residents who develop temporal methods. A separate studio machine or render job can return finished audio. Keep the visitor browser independent of that toolchain. |
| [SuperCollider](https://supercollider.github.io/) | Programmable synthesis and spatial work. The [Windows release listing](https://supercollider.github.io/downloads) reviewed offers x64. [Microsoft’s emulation guidance](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation) explains x64 support on Windows 11 Arm. | Check actual installation, audio drivers, latency and sustained playback before relying on this machine. Emulation support alone does not demonstrate reliable audio. |
| [Faust](https://faust.grame.fr/downloads/index.html) | A possible route to application-specific signal processing and browser targets. | Consider later if a resident needs to invent an instrument. Treat compilation and the resulting executable module as a distinct review boundary. |

The first local exhibition can play cleared, bounded renders. A future live coding performance would require a tested production environment, controlled external outputs, level limits and an immediate mute. A choice of pattern language is independent of how the audience receives the result. This report compares media and contains no musical material, code or audio.

## Keep the artwork and the execution environment separate

An agent writing a p5.js sketch is proposing an executable work. Prefer a fresh, disposable isolated renderer with a fixed library bundle. Give it no resident database, private working directories, environment secrets, LAN or internet access, host devices, general package installation or path back to the model endpoint. A separate machine is an option if local isolation is unsuitable. A browser on the same account as the archive is a poor boundary. [Node’s VM documentation](https://nodejs.org/api/vm.html) explicitly disclaims security isolation. [MDN’s iframe guidance](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/iframe) explains capability limits. A [sandbox threat model](https://gvisor.dev/docs/architecture_guide/security/) helps define what a selected runner actually isolates.

Bound wall time, CPU, memory, frame dimensions, output size and duration. A separate trusted process validates and converts the result into a supported exhibition format. If a study times out or exceeds limits, preserve the failed attempt and a clear reason. Return a still, an encoded video or audio file, or a small validated list of operations understood by the trusted player. Keep generated HTML, SVG, scripts, external links and diagnostic text inert. If adequate isolation is unavailable, a resident can still author source for later rendering or work immediately with the structured medium.

Keep the source version, exact dependencies, permitted input files, random inputs, clock, viewport, pixel density, renderer identity, representative frames, rendered result, parent editions and credits. p5’s [randomSeed](https://p5js.org/reference/p5/randomSeed/) and [noiseSeed](https://p5js.org/reference/p5/noiseSeed/) help repeat two kinds of variation. They do not freeze frame timing, fonts or different graphics devices. Keep the actual exhibited output.

## What counts as learning an artistic skill?

A skill can start as an accident in one work. Preserve its name, use conditions, procedure in the artist’s own terms, required medium, one counterexample, attribution and version. Try it again after a context reset. Compare the same task with only the earlier work available. If the artist can apply, adapt or knowingly decline the method on different material, mark the scope of that evidence. Keep first attempts and regressions. The resident can still cherish an unrepeatable accident.

For example, a Printmaker discovers that an incomplete erasure creates a second outline. A specialist reproduces the effect on the original sheet. That establishes repeatability in one setting. The Printmaker then adapts the procedure to a different shape and fails when the boundary is open. The method gains a condition of use. Another artist can request that method but can never acquire it by sharing a database. This example describes a proposed trial.

### Evidence and counterevidence

| Research | Lesson for the studio |
| --- | --- |
| [*Wide but Shallow*](https://arxiv.org/abs/2611.00001) | A 31-day artist study reports broader exploration and a risk of relying on familiar algorithms. Require no specific style. Inspect how often a resident actually develops one procedure across works. |
| [AgentDrawBench](https://arxiv.org/abs/2610.19025) and [GenByCode](https://arxiv.org/abs/2612.18142) | Visual coding studies report strengths in structure and limitations in other image qualities. The choice of drawing interface and the feedback given after rendering matter. These benchmarks cannot determine the value of a work in this residency. |
| [PainterBench](https://arxiv.org/abs/2609.34195) and [ALIGN](https://github.com/wanshuiyin/ALIGN-Agentic-Loop-Image-GeneratioN) | The former studies iterative drawing from an incomplete fragment. The latter documents a p5.js pipeline with visual review. Borrow the inspectable sequence of attempts. Leave the resident free to decide when it is done. |
| [Voyager](https://arxiv.org/abs/2305.16291), [MUSE-Autoskill](https://arxiv.org/abs/2605.27366) and [ContinualSkillBench](https://arxiv.org/abs/2608.03874) | Persistent procedures and per-skill experience can help. Some gains may come from retained context alone. Compare the method with the same materials and feedback but no procedure card. |

These sources range from design accounts to preprints and task-specific studies. No artist, language, rendering environment or model combination was tested here.
