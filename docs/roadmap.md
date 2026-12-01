# Roadmap

## Stage 1: done

Song, structure and harmony (engine v0.7, generator v0.3); pads (2-note and 3-note, root or smooth, clean or hold, G3-E5);
shared density plan with a constant pad and the other pad entering voice by voice; Moog 960 bass (Berlin School techniques:
step add/drop by density, odd lengths, transposition fitted or strict, pattern bank per section, gradual mutation);
tenor, alto and descant lines (rhythm by phrase, guide-tone and melodic pitch); density filter (even, flatten, contrast;
constant pad exempt); LilyPond score; MIDI; piece scripts; web app.

## Stage 2: in progress

**Done:** the sequencer framework (`seqcore.py`: abstract values in chord or scale space; adapted, transposed and
independent harmonic modes; register and instrument profiles; density from the shared plan; section variants, resets and
gradual change; monophony and slides) and the first engine, **Seq 960** (`seq960.py`: three assignable rows, Play / Rest /
Skip / Stop). One instance of each sequencer, each on by default (script section `sequencers:`). Test fixtures
(`fixtures.py`: C-F-G-C and any triad progression). The other eight engines (`seqengines.py`): **Euclidean,
Polymetric, TB-303, Turing Machine, Metropolix, Marbles, René, Nodal**, each with a fixed character and one
signature control. Every sequencer can follow the chords or stay static in the home key, and the density filter
thins sequencers by pattern step, so the same steps fall silent throughout.

**Done (27 November 2026):** **Seq Drift** (`seqdrift.py`, a tenth sequencer, off by default), ported from the browser Drift
sequencer: four lanes over a one-bar loop that cross to each new Stage 2 chord one step at a time (arrival rate scaled to
the chord's length), a bass pedal lag, a wandering pace, and rests over chords shorter than `min_chord_bars`. The harmony
engine's slowest chord is four bars, so the eight-bar case from the browser notes is not reachable yet. `seqcore.realise`
gained two optional step keys (`chord_t`, `reg`) for it.

**Done (28 to 30 November 2026), prompt to piece:**
- **Explicit curves** (`curve.curve: explicit`): sound and activity levels written by section, with a glide into each
  section; order, similarity, energy and balance derive from them. The density plan can follow them
  (`orchestration.contour: curve` or `curve_split`).
- **Chart harmony** (`harmony.style: chart`) and explicit structure, so a script can write stages 1 to 3 itself.
- **One-page sheet** (`piece_sheet.py`) and a **script-first app** (written stages count as accepted; Sheet tab).
- **One command** (`piece.py script.yaml --all`).
- **Ableton Live export** (`live_export.py`): Arrange (whole-song files) and Session (clips per section) with carry, cut
  and trim policies at section boundaries; empty clips keep every part folder at one file per section. Trialled in Live 12
  on 30 November: Follow Action per row follows the arrangement.

**Done (1 December 2026):** the **MIDI audit** (`audit.py`, `midi_read.py`, `docs/audit-v0.1.md`): reads the exported
MIDI, measures sustained notes and onsets per bar against the piece's own range, and compares them with the curves and
the density plan. It reports residuals, correlation, section pairs in the wrong order (with the stage where the order was
lost) and a response table of which families follow which curve. `piece.build` gained an optional `curves` override.

**Done (1 December 2026), participation** (`participation.py`, script section `participation`, off by default): parts enter
and leave as the sound or activity curve crosses a threshold, by explicit rules per part, kind or id, or spread automatically.
Chosen after listening to an 8-track prototype: sequencers that sounded in every bar did not contribute to the energy
curve, and letting them rest did. The audit gained a presence table and its reference builds respect participation.

**Done (1 December 2026), shortest note:** sequencers keep note starts at least a semiquaver apart by default (`min_note`).
Only Seq Metropolix's ratchets went below it; they are now fitted to the limit.

**Next, in agreed order:**
1. **Curves to parts, the rest** (the audit measures it): the density plan follows the written curve exactly (continuous
   per-bar targets instead of five levels, and no one-level-per-phrase lag at section starts), pad voices spread across the
   sound curve, Seq Drift thinning with the activity level, Drift-style arrival for pads and bass so parts cross to a new
   chord one at a time. Participation (done) covers whether a part plays; this covers how much.
1b. **Bounded refinement loop in code:** try a few seeds and settings, keep the candidate that the audit scores best, report
   the history. Later, once the audit's numbers have been checked against listening.
2. **Round trip:** from the app back to a script version.
3. **Album overview page** for a session of about ten pieces; a skill holding the prompt-to-piece procedure.
4. **Spec note to carry:** sound and activity are independent dials (the same density can come from different
   combinations); record this when the specification for this part is finalised.

**Known limits found in use (30 November 2026):**
- The density plan moves one level per phrase toward its target, so a sudden drop in a written curve shows slowly; a
  curve value of 0 does not guarantee silence; the constant pad is exempt.
- Sections must fit the phrase settings (4 to 8 bars by default), so a 2-bar section is impossible and each curve span
  needs its own section. Chords may be any whole number of bars.
- The chart has no rest or silence, no `5` (power chord) quality, and no strict bass pedal: a slash chord puts its bass
  note in the bass part, but the bass also plays other chord tones.
- Open chords (`sus2`, `sus4`) can make the scale reading fall to the major mode (seen in C minor with `Csus2` and
  `Gsus4/C`, which read as C major and put B natural in the bass). Not yet investigated.
- Seq Drift sounds only over chords of `min_chord_bars` (4 by default) or longer. Open questions: whether `xN` should
  repeat a group of chords; Bdim openings in minor keys in song style (observed, not investigated).

**Decided:** the TR-808 becomes a separate **drum family** (with the Groove drummer), not one of the sequencers.
Sequencers are aimed at soft synths (Diva, Repro-1, Repro-5 and others); the Model D bass stays its own family.

**Done (26 November 2026):** the **rhythmic counterpoint family** (`counterpoint.py`, design in
`docs/rhythm-family-v0.1.md`): four voices composed rhythm first (density, participation, their change, conventionality,
interdependence, coordinated or independent evolution, motif repetition by section) and then given pitch by a Markov
interval chain or a step pattern advanced by notes. It evolves independently of the shared density plan.

**Plan agreed 26 November 2026:**

1. **Drum family:** done 26 November 2026 (`drums.py`, design in `docs/drum-family-v0.1.md`): Drum Machine, Drummer
   (for Superior Drummer) and Percussion, with conclusiveness from conclusive to ambient.
2. **Listening sessions in Logic:** run the generator, audition the files with real instruments, and note what sounds
   wrong, dull or promising. Most output so far has been checked by tests and scores, not by ear.
3. **Gap review:** set the next priorities from the listening notes.

Candidates already identified for after the gap review (to be weighed against the listening notes):

- **Regenerate one part, keep the rest:** lock and new-seed controls per family or part in the app, using the
  engine's existing staged acceptance and locks.
- **Quick preview in the browser:** simple playback with per-part mute and a play position on the score; a first step
  towards live mode.
- **Per-section settings** (item 2 below).
- **Run library:** past runs with a rating and a short note, so good results are easy to find again.
- Held back for now: MIDI controller curves for sequencers (e.g. filter sweeps following the density plan), more pitch
  engines and learned tables.


1. **Line embellishments:** a harmonic-adherence setting per line; extensions, suspensions, passing and neighbour notes,
   appoggiaturas, anticipations. (Could come first, as Stage 1.1.)
2. **Per-section settings** in the script (`sections:`) and a sections table in the app.
3. **More pitch engines for the rhythm family:** any of the nine sequencers as a voice's pitch engine, an arpeggiator,
   a random walk, learned or second-order Markov tables.
4. **Rhythm family refinements:** range following the density curve, per-voice relationships (parallel, responsive),
   per-section settings.
5. **Instrument profiles**: the sequencer framework has mono synth, poly synth and no-velocity profiles; extend to named
   instruments (Model D, Kobol, Poly-800, Diva, Repro-1, Repro-5) across all families.
6. **Drum family:** TR-808-style pattern lanes (accents, A/B variations, fills) and the Groove drummer, on MIDI channel 10.
7. **Live mode:** the engine generates a bar or phrase ahead and streams events over a WebSocket; the browser plays them
   through Web MIDI with timestamps (Chrome or Edge). Parameter changes apply from the next bar or phrase.

## Sources

Design history: Music_Vault/Composition/Generative Composition (integration handoff 2026-11-20, documents 03, 04, 06,
source inventory 2026-11-25) and the Experiment 30-32 packages.
