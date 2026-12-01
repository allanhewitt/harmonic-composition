# Piece script v0.1

**Status:** implemented (Stage 1). Checked by `tests/test_stage1_parts.py` and `tests/test_api.py`.

A piece script is a YAML file with up to ten sections. Only `piece` is required; anything left out takes its default.
Unknown sections are refused, so a typing mistake is reported rather than silently ignored. Unknown keys inside a section
are kept and passed to that stage.

## Running a script

- **One command:** `cd engine && python3 piece.py ../pieces/examples/td_d_dorian_slow_evolution.yaml --all` builds the
  parts, draws the one-page sheet (`<stem>_sheet.html`: sections, the chord under every bar, the sound and activity
  curves, the density levels), zips the MIDI (`<stem>_midi.zip`, the Arrange export) and writes the Live Session export
  (`<stem>_live.zip`). `--sheet`, `--zip` and `--live` do one each.
- **Two exports for Ableton Live.** *Arrange*: one whole-song MIDI file per part, all starting at bar 1 (drop each onto
  a track in Arrangement View). *Session*: one clip per part per section, one scene per section (see `live` below).
  The app always writes both and links each: "Arrange: whole-song MIDI (zip)" and "Session: clips per section (zip)".
- **In the app:** opening a script that writes its own stages (`structure.model: explicit`, `curve.curve: explicit`,
  `harmony.style: chart`) shows the Sheet tab. Those stages count as accepted ("in the script"), so Generate parts needs
  no review. Stages the script leaves to the app still go through the preview and accept steps. Each run keeps the sheet.

```yaml
piece:          # step 1
  title: Night Transit
  key: A minor            # tonic + mode (major, minor, dorian, phrygian, lydian, mixolydian, locrian)
  tempo: 112              # beats per minute of the notated beat: dotted crotchet in 6/8 and 12/8, minim in 2/2;
                          # score and MIDI agree (MIDI is written in crotchets)
  meter: 4/4              # 4/4, 3/4, 6/8, 12/8, 2/4
  length: 64              # target in bars, or a range 64..96 (the form uses the nearest length it can fill)
  seed: 5                 # or auto; the resolved script saved with each run records the seed (and key, tempo,
                          # length) actually drawn, plus every effective harmony setting, so it rebuilds the piece
stages:         # which alternative of each stage to take (the app raises these for New variant)
  structure_variant: 0    # 0 is the first structure the settings give; 1, 2, ... are the alternatives
  harmony_variant: 0      # the same for the chord chart
structure:      # step 2 (GCL Version One v0.3 form models)
  model: verse_chorus     # verse_chorus, aaba, cyclic, through_composed, evolving, arch, modular, auto, explicit
  sections: 5..9
  section_length: 8..24
  phrase_length: 4..8
  intro: true
  bridge: true
  outro: true
  recurrence: 70
  contrast: 40
  symmetry: 60
  repeats_keep_shape: true
  explicit: "intro 8\nverse 16\n..."   # used by model: explicit
curve:          # optional overall curves (sound, activity, energy, balance, order, similarity); off by default
  curve: none             # none, auto (suits the form), random, explicit, an entry id (song_role, arch, ...), a dict per curve, or a chain
  levels: |               # curve: explicit. One line per section, levels 0 to 1; an arrow ramps across the section
    [intro]    sound 0.15 -> 0.40  activity 0.05 -> 0.15
    [verse]    sound 0.50          activity 0.30 -> 0.50
    [verse 2]  sound 0.60          activity 0.60          # [verse 2] is that one only; [verse] covers the rest
                          # leave out sound or activity and it follows the other. Order and similarity follow the mean.
  glide: 2                # explicit: the first bars of each section move in from the one before (0 = straight to the new level)
  lead_in: auto           # auto, off (none also works), on, a number of bars, or {bars: 2, overrides: {3: 'dip:1'}}
  balance: none           # none, neutral, sustained, busy, sustained_to_busy, busy_to_sustained, alternate, a number or a list
                          # the resolved script adds curve.chosen (read-only). With a curve chosen the structure may follow a
                          # shape's turning points (free forms), and the density plan can follow the energy curve
                          # (orchestration contour: curve).
harmony:        # step 3: any harmonic engine setting (see engine/harmonic_engine.py DEFAULT_SETTINGS)
  style: song             # song (corpus phrases, cadences), loop (held chord loops in the home key) or chart (your own chords)
  chart: |                # style chart: chords per section, each chord followed by its length in bars
    [verse]  Am4 F4 C2 G2        # [verse] covers every verse; [verse 2] only the second. A shorter line repeats to fill the section.
    [outro]  Am:16               # slash chords E/G#2 work; a colon gives lengths of 10 or more; R:4 on a line sets 4 units per bar; xN repeats the chord before it
  loop: auto              # style loop: auto, a loop name (tonic_subdominant, tonic_flat_seventh, ...), or your own: "1:4 4:4 b7:2 1:2"
  loop_sections: same     # style loop: same loop in every new section, or vary (each new section takes another)
  loop_colour: plain      # style loop: plain, add9 (madd9 on minor chords) or sus2
  rates: ['1/4', '1/2']   # chords per bar allowed: 1/4 = four-bar chords ... 4 = quarter-bar chords
  interest: 0.5
  interest_contour: flat  # flat, rising, arch, contrast
pads:           # step 4
  pad2: {enabled: true, tones: 1-3, voicing: smooth, articulation: hold, low: 55, high: 76, velocity: 60}
  pad3: {enabled: true, voicing: smooth, articulation: hold, low: 55, high: 76, velocity: 60}
orchestration:  # the shared density plan (levels 1-5) used by pads, bass and lines
  constant: pad2          # this pad plays throughout
  contour: role           # role, rising, arch, flat, curve (energy curve), curve_split (sound and activity separately); the last two need curve: set above
  randomness: 0.5
  phrase_changes: 0.5     # 0 = change only at section starts
  low: 1
  high: null              # null = the variable pad's top level
  velocity_step: 3
  seed: 1
bass:           # Moog 960-style sequencer bass
  enabled: true
  length: 8               # 3-16 steps
  grid: '8'               # '8' quavers, '16' semiquavers
  gate: 0.5
  transpose: fitted       # fitted or strict
  reset: section          # section, phrase, never
  mutation: 0.3
  low: 28
  high: 52
  seed: 1
lines:
  enabled: true
  seed: 1
  tenor:   {low: 45, high: 62}
  alto:    {low: 57, high: 72}
  descant: {low: 72, high: 88}
sequencers:     # one instance of each machine, each on unless enabled: false. Each has a fixed character:
                # the shared settings below, plus its signature control. Other keys are design defaults.
  m960:                     # Moog 960: one fixed 8-step pattern, fitted to each chord
    enabled: true
    follow: chords          # chords (fit each chord) or static (stay in the home key, ignore the chords)
    length: 8               # signature: 2-16 steps
    low: 60
    high: 84
    profile: mono_synth     # mono_synth, poly_synth, mono_hw_novel (no velocity)
    channel: 6              # 0-based; 9 (MIDI channel 10) is kept for drums
    min_note: auto          # shortest gap between note starts: auto (a semiquaver), '4', '8', '16', '32'
    seed: 1
    # script-only: harmonic, value_space, grid, rows {a, b, c}, skip_rate, stop_rate, time_rate, reset, mutation,
    # section_variants, anchor, velocity, accent, program
  euclid:  {cycle: 16}              # three lanes of evenly spread pulses; cycle 8, 12 or 16 steps (poly synth)
  poly:    {loops: 5-7-8}           # three loops drifting against the bar: 3-5-7, 5-6-7, 5-7-8, 7-9-11 (poly synth)
  tb303:   {slide: 0.25}            # 16-step phrase with rests, accents, octave jumps; share of slides 0-1
  turing:  {change: 0.3}            # 16-step loop; chance per pass of one step being rewritten 0-1
  metro:   {ratchet: 0.35}          # eight stages: holds, single hits, ratchets; share of ratchets 0-1
  marbles: {spread: 0.5}            # chance-driven notes near the last one, with deja vu; largest move 0-1
  rene:    {path: cartesian}        # 4 x 4 grid read along a path: cartesian, snake, diagonal
  nodal:   {branching: 0.5}         # phrases joined by weighted links; 0 = strongest link, 1 = all equally likely
  drift:                            # four lanes that arrive at each new chord step by step; OFF unless enabled: true
    enabled: false
    arrival: 0.6            # signature: share of each chord's length over which the pattern crosses to it (0.05-1)
    lag: 0.75               # bass pedal lag: the bass holds the old root until this share of upper steps has arrived
    min_chord_bars: 2       # sounds only over chords at least this long (0 = every chord); slowest written today is 4
    # script-only: density 0.45 (lane density target at level 3), flip 0.08 (gate change per loop), move 0.15 (pitch
    # move per loop), drift true (wandering pace: still stretches, then movement), low/high/anchor, velocity, accent.
    # Follows the chords by definition: follow: static or another harmonic mode is refused. Channel 15 (shared with Nodal).
  # every machine also takes enabled, follow, low, high, profile, channel and seed (channels 6-8, 10-15 by default)
rhythm:         # rhythmic counterpoint family: voices composed rhythm first then pitch (off by default)
  enabled: false
  voices: 3               # how many voice parts to write, 1 to 4 (v1 to v4 below)
  follow: chords          # chords, or static (home key)
  grid: '8'               # onset spacing: '4', '8', '16'
  shortest: '16'          # shortest note
  conventionality: 50     # 0-100
  interdependence: 65     # 0-100
  evolution: coordinated  # coordinated, independent, steady
  window: 8               # bars between target changes
  cycle: 64               # bars per coordinated cycle
  repetition: 70          # 0-100
  seed: 1
  v1: {name: Voice 1, density: 45, density_change: 40, participation: 85, participation_change: 50,
       engine: markov, table: smooth, adherence: 0.4, pattern: [0, 2, 1, 2, 0, 3, 1, 2],
       low: 67, high: 84, velocity: 84, channel: 0, program: 73}
  v2: {density: 25, density_change: 30, participation: 75, participation_change: 40, low: 60, high: 76, channel: 1}
  v3: {density: 20, density_change: 50, participation: 80, participation_change: 60, low: 52, high: 69, channel: 3}
  v4: {density: 25, density_change: 20, participation: 90, participation_change: 30, low: 40, high: 57, channel: 4}
  # engine: markov or step; table: smooth, angular, narrow, wide, or a 9 x 9 list. See docs/rhythm-family-v0.1.md.
drums:          # drum family on MIDI channel 10, General MIDI map (off by default). See docs/drum-family-v0.1.md.
  machine: {enabled: false, name: Drum Machine, style: berlin, conclusiveness: 70, velocity: 96, seed: 1}
  drummer: {enabled: false, name: Drummer, style: motorik, feel: 0.4, conclusiveness: 75, velocity: 92, seed: 1}
  percussion: {enabled: false, name: Percussion, lanes: shakers_rims, conclusiveness: 30, evolution: plan,
               velocity: 80, seed: 1}
  # style: berlin, synthpop, motorik, four, halftime, pulse; lanes: shakers_rims, metals, toms_hands
  # map: {kick: 36, snare: 38, hatc: 42, ...}   change any note for another kit layout
participation:  # parts enter and leave with a curve (off by default). See "Participation" below.
  enabled: false
  mode: explicit          # explicit: the rules under parts.   auto: spread the entries across the curve
  curve: activity         # activity or sound: the curve the rules read
  hysteresis: 0.05        # a part leaves this far below the value at which it entered
  parts: {}               # explicit: {m960: {enter: 0.15}, drums: {enter: 0.3, exit: 0.2, curve: activity}}
  order: []               # auto: part ids, names or kinds in the order they enter (empty: sequencers, then drums)
  start: 0.15             # auto: where the first part enters
  end: 0.8                # auto: where the last part enters
density:        # final filter on pads, lines and sequencers (sequencers lose whole pattern steps)
  keep: 100               # 0-100
  mode: even              # even, flatten, contrast
  parts: {}               # per-part keep, e.g. {descant: 50, tb303: 60}; the mode does not apply to sequencers
  randomness: 0.3
  exempt: [constant]      # never thinned; 'constant' = the pad named in orchestration.constant
  seed: 1
output:         # command line only; the web app manages its own folders
  folder: piece_output
  stem: null
  score: true
  midi: true
  program_change: false   # Arrange files: true writes the part's program number at tick 0 (a patch change on import)
  expression: false       # Arrange files: true writes CC11 = 127 at tick 0 (in Logic this also starts a late part at bar 1)
  anchor: true            # a centred pitch wheel at the last tick, so every part is as long as the song
```

## Participation (`participation`)

The density plan sets how much a part plays. Participation sets whether it plays at all, so the arrangement follows the
curve: a sequencer joins as the piece builds and drops out as it falls, instead of sounding in every bar at a lower density.
It needs a curve (`curve.curve` set, or an explicit curve) and is off by default.

A part is judged once per phrase, on the mean of its curve over that phrase. It **enters** when the mean reaches `enter` and
**leaves** when it falls below `exit` (default `enter` minus `hysteresis`, so a part on the border does not flicker). While a
part is out, notes that start in the phrase are removed, and a note still sounding at the boundary into an out phrase is cut
there. While it is in, it plays as the density plan says.

```yaml
participation:
  enabled: true
  curve: activity
  parts:                       # explicit: you choose each entry
    m960:   {enter: 0.15}      # Seq 960 is in from an activity of 0.15
    drums:  {enter: 0.30}      # a kind (seq, drums, bass, line, pad, voice) sets every part of it
    tb303:  {enter: 0.45}
    euclid: {enter: 0.60, exit: 0.50}
    turing: {enter: 0.75, curve: sound}   # one rule can read the other curve
```

Or let the app spread the entries (`mode: auto`): the parts in `order` (default: every sequencer in the order of the parts,
then the drums) enter at evenly spaced values from `start` to `end`, each leaving `hysteresis` lower.

- A rule key is a part id (`tb303`), a part name (`Seq 960`) or a kind (`seq`); an id beats a name and a name beats a kind.
  A key that matches no part is an error that lists the ids and kinds in the piece.
- The constant pad (`orchestration.constant`) never rests; naming it by id or name is an error. Parts with no rule, including
  bass, pads and lines, are left alone.
- The curve values are the ones the script sets, so a written level of 0.15 resolves a little off after the glide into each
  section; leave a margin of 0.03 to 0.05 between a section's level and a threshold.
- The record is kept in the parts document under `participation` (rules, phrase starts, and in or out for each phrase), and
  the audit prints a presence table from the MIDI.

## Live Session export (`live`)

```yaml
live:
  enabled: false            # the app and --all/--live switch it on; the script default is off
  boundary: carry           # what happens to a note still sounding at the end of its section: carry, cut or trim
  per_part: {drums: cut}    # a part's name, id or kind overrides the general policy
  min_remainder_beats: 1.0  # carry only if at least this much of the note is left
  carry_velocity: 0.85      # a carried note restarts at this share of its original velocity
  trim_gap_ticks: 30        # trim: end this many ticks before the bar line
  program_change: false     # false: no program change at the start of each clip (it would switch a hardware synth's
                            # patch every time a clip launches); true writes the part's program number as before
  expression: false         # true writes CC11 = 127 at the start of each clip
  anchor: true              # centred pitch wheel on each clip's last tick, so the clip is exactly one section long
  conductor: true           # tempo, meter and the section's key travel with every clip
  empty_clips: true         # a part that is silent in a section gets an empty clip, so every part folder has one file
                            # per section; false leaves that slot without a file
  scene_files: true         # scenes/NN Section.mid: every part of one section in one file
```

Written to `<stem>_live/` and zipped as `<stem>_live.zip` (relative paths): `parts/NN Part name/SS Section.mid`
(one clip per part per section, from tick 0), `scenes/SS Section.mid`, `<stem>_launch_sheet.md` and
`<stem>_live_manifest.json` (every boundary note: part, join, bar, pitch, action, remainder). A silent part gets an empty clip
(one file per section in every part folder). The Arrange files and everything else are unchanged.

## Known limits (30 November 2026)

Seen while writing pieces by hand; none has been fixed yet.

- **Sections:** each curve span needs its own section, and a section must fit the phrase settings (4 to 8 bars by
  default). Chords can be any whole number of bars, so a 5-bar chord is fine inside a section but a 2-bar section is not.
- **Chord qualities:** `""`, `m`, `dim`, `add9`, `maj7`, `6`, `maj9`, `sus2`, `sus4`, `7`, `m7`, `madd9`, `m9`, `m6`, `m7b5`.
  Write flats as `b` (`Bb`), `Cm(add9)` as `Cmadd9`, and lengths as `Cm:8`. There is no `5` (power chord) and no rest or silence.
- **Slash bass:** `Bb/C` puts C in the bass part, but the bass also plays other chord tones, so it is not a strict pedal.
- **Open chords:** `sus2` and `sus4` can make the scale reading fall to the major mode (C minor with `Csus2` and
  `Gsus4/C` read as C major from that point, and the bass plays B natural). Use with care until this is investigated.
- **Curves:** the density plan moves one level per phrase, so sudden drops show slowly; 0 does not guarantee silence;
  the constant pad is exempt. Use a low `orchestration.randomness` (0.1) for written curves.
- **Shortest note:** every sequencer keeps its note starts at least a semiquaver apart (`min_note: auto`). Seq Metropolix fits
  its ratchets to it (a triplet ratchet over two pulses becomes two notes), and any other step that would start closer than
  the limit to the one before it is dropped. A sequencer whose own `grid` is finer ('32') keeps that pulse under `auto`; a
  named `min_note` is strict. This limits the gap between starts, not how long a note sounds (gated notes are shorter than
  their step).
- **Seq Drift** sounds only over chords of `min_chord_bars` (4 by default) or longer.

## Reserved for v0.2

`sections:` will hold per-section overrides keyed by section label (for example `bridge 1: {density: {keep: 40}}`).
It is not accepted yet, so a v0.1 script cannot depend on it by mistake.
