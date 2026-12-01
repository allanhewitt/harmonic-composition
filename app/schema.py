"""Menu definitions for the front end, generated alongside the engine's own defaults.

Each field names its place in the piece script (`path`), how to show it, and its allowed values. Settings that
are not listed here can still be set in the script view; they are kept when the menus change other values.
"""
import composition_generator as C
import curves as CV
import gcl_structure as G
import harmonic_engine as H
import parts as PT
import orchestration as O
import bass960 as B
import thinning as T
import seqcore as SC

KEYS = [f'{t} {m}' for m in C.MODES for t in C.TONICS]
RATES = [('1/4', '4 bars'), ('1/3', '3 bars'), ('1/2', '2 bars'), ('2/3', '1½ bars'), ('1', '1 bar'),
         ('2', '½ bar'), ('4', '¼ bar')]


def sel(path, label, choices, help=''):
    return dict(path=path, label=label, type='select', choices=[c if isinstance(c, (list, tuple)) else (c, c) for c in choices],
                help=help)


def num(path, label, lo, hi, step=1, help=''):
    return dict(path=path, label=label, type='number', min=lo, max=hi, step=step, help=help)


def rng(path, label, lo=0.0, hi=1.0, step=0.05, help=''):
    return dict(path=path, label=label, type='range', min=lo, max=hi, step=step, help=help)


def txt(path, label, help=''):
    return dict(path=path, label=label, type='text', help=help)


def flag(path, label, help=''):
    return dict(path=path, label=label, type='bool', help=help)


def pad_fields(pid, two):
    f = [flag(f'pads.{pid}.enabled', 'Include')]
    if two:
        f.append(sel(f'pads.{pid}.tones', 'Chord tones', [('1-3', '1st + 3rd'), ('1-5', '1st + 5th'), ('3-5', '3rd + 5th')]))
    f += [sel(f'pads.{pid}.voicing', 'Voicing', [('smooth', 'Smooth (inversions)'), ('root', 'Root position')]),
          sel(f'pads.{pid}.articulation', 'On chord change', [('hold', 'Hold shared notes'), ('clean', 'Re-strike all')]),
          num(f'pads.{pid}.low', 'Lowest note (MIDI)', 24, 108), num(f'pads.{pid}.high', 'Highest note (MIDI)', 24, 108),
          num(f'pads.{pid}.velocity', 'Velocity', 1, 127)]
    return f


def line_fields(lid, label):
    return [num(f'lines.{lid}.low', f'{label}: lowest (MIDI)', 24, 108), num(f'lines.{lid}.high', f'{label}: highest (MIDI)', 24, 108)]


def seq_fields(eid, specific, help=''):
    """Shared settings plus the machine's signature control(s); everything else is the machine's character
    (still reachable from the script)."""
    p = f'sequencers.{eid}'
    return ([flag(f'{p}.enabled', 'Include'),
             sel(f'{p}.follow', 'Harmony', [('chords', 'Follow the chords'), ('static', 'Static (home key)')])]
            + specific
            + [num(f'{p}.low', 'Lowest note (MIDI)', 12, 115), num(f'{p}.high', 'Highest note (MIDI)', 12, 120),
               sel(f'{p}.profile', 'Instrument', [('mono_synth', 'Mono synth (Diva, Repro-1…)'), ('poly_synth', 'Poly synth (Repro-5…)'),
                                                  ('mono_hw_novel', 'Mono synth, no velocity')]),
               sel(f'{p}.min_note', 'Shortest note', [('auto', 'Semiquaver (default)'), ('4', 'Crotchet'), ('8', 'Quaver'), ('16', 'Semiquaver, strict'), ('32', '32nd note')],
                   help='No two notes start closer than this; Seq Metropolix fits its ratchets to it.'),
               num(f'{p}.channel', 'MIDI channel (0-15; 9 is drums)', 0, 15),
               num(f'density.parts.{eid}', 'Keep (%), overrides the density filter', 0, 100),
               txt(f'{p}.seed', 'Seed')])


SEQ_PANELS = [
    ('m960', 'Seq 960', 'Moog 960: a fixed 8-step pattern, fitted to each chord.',
     [num('sequencers.m960.length', 'Steps', 2, 16)]),
    ('euclid', 'Seq Euclidean', 'Three interlocking lanes, pulses spread as evenly as possible.',
     [sel('sequencers.euclid.cycle', 'Cycle', [(8, '8 steps'), (12, '12 steps'), (16, '16 steps')])]),
    ('poly', 'Seq Polymetric', 'Three short loops of different lengths drifting against the bar.',
     [sel('sequencers.poly.loops', 'Loop lengths', [('3-5-7', '3, 5, 7'), ('5-6-7', '5, 6, 7'), ('5-7-8', '5, 7, 8'), ('7-9-11', '7, 9, 11')])]),
    ('tb303', 'Seq TB-303', 'A 16-step phrase with rests, accents, octave jumps and slides.',
     [rng('sequencers.tb303.slide', 'Slide amount')]),
    ('turing', 'Seq Turing', 'A 16-step loop that slowly changes through the piece while keeping its identity.',
     [rng('sequencers.turing.change', 'Change amount', help='Chance per pass of one step being rewritten.')]),
    ('metro', 'Seq Metropolix', 'Eight stages of different lengths: holds, single hits and ratchets.',
     [rng('sequencers.metro.ratchet', 'Ratchet amount')]),
    ('marbles', 'Seq Marbles', 'Chance-driven notes near the last one, with deja vu memory.',
     [rng('sequencers.marbles.spread', 'Spread', help='Largest move between notes.')]),
    ('rene', 'Seq René', 'A 4 x 4 grid read along a path, so the order is not linear.',
     [sel('sequencers.rene.path', 'Path', [('cartesian', 'Cartesian (X every step, Y every third)'), ('snake', 'Snake'),
                                            ('diagonal', 'Diagonal')])]),
    ('nodal', 'Seq Nodal', 'A network of short phrases joined by weighted links.',
     [rng('sequencers.nodal.branching', 'Branching', help='0 = mostly the strongest link; 1 = links equally likely.')]),
    ('drift', 'Seq Drift', 'Four lanes that arrive at each new chord one step at a time. Slow harmony only; off unless switched on.',
     [rng('sequencers.drift.arrival', 'Arrival', 0.05, 1.0, help='Share of the chord\'s length over which the pattern crosses to the new chord.'),
      rng('sequencers.drift.lag', 'Bass pedal lag', help='The bass holds the old root until this share of the upper steps has arrived.'),
      num('sequencers.drift.min_chord_bars', 'Slowest chord to sound over (bars)', 0, 32,
          help='Drift rests over chords shorter than this; 0 = every chord. The harmony engine\'s slowest chord is 4 bars.')]),
]


def rhythm_voice_fields(k, label):
    p = f'rhythm.{k}'
    return [num(f'{p}.density', 'Density (% of onset slots)', 1, 100),
            num(f'{p}.density_change', 'Density change (swing over the piece)', 0, 100),
            num(f'{p}.participation', 'Participation (% of time sounding)', 1, 100),
            num(f'{p}.participation_change', 'Participation change', 0, 100),
            sel(f'{p}.engine', 'Pitch engine', [('markov', 'Markov (interval table)'), ('step', 'Step pattern (advanced by notes)')]),
            sel(f'{p}.table', 'Markov table', [('smooth', 'Smooth'), ('angular', 'Angular'), ('narrow', 'Narrow'), ('wide', 'Wide')],
                help='A custom 9 x 9 table can be set in the script.'),
            rng(f'{p}.adherence', 'Harmonic adherence', help='0 ignores the chords; 1 keeps strong notes on chord tones.'),
            num(f'{p}.low', 'Lowest note (MIDI)', 12, 115), num(f'{p}.high', 'Highest note (MIDI)', 12, 120),
            num(f'{p}.channel', 'MIDI channel (0-15; 9 is drums)', 0, 15),
            txt(f'{p}.name', 'Name')]


def schema():
    return [
        dict(id='piece', label='Piece', help='Step 1: the song parameters.', fields=[
            txt('piece.title', 'Title'),
            sel('piece.key', 'Key', KEYS),
            num('piece.tempo', 'Tempo (BPM)', 30, 240),
            sel('piece.meter', 'Meter', ['4/4', '3/4', '6/8', '12/8', '2/4']),
            txt('piece.length', 'Length (bars)', 'A target such as 64, or a range such as 64..96.'),
            txt('piece.seed', 'Seed', 'Any number or word. The same seed gives the same piece.')]),
        dict(id='structure', label='Structure', help='Step 2: sections and phrases.', fields=[
            sel('structure.model', 'Form model', G.MODELS),
            txt('structure.sections', 'Sections', 'Number or range, e.g. 5..9.'),
            txt('structure.section_length', 'Section length (bars)', 'e.g. 8..24'),
            txt('structure.phrase_length', 'Phrase length (bars)', 'e.g. 4..8'),
            flag('structure.intro', 'Intro'), flag('structure.bridge', 'Bridge'), flag('structure.outro', 'Outro'),
            num('structure.recurrence', 'Recurrence', 0, 100), num('structure.contrast', 'Contrast', 0, 100),
            num('structure.symmetry', 'Symmetry', 0, 100),
            flag('structure.repeats_keep_shape', 'Repeats keep their length and phrases'),
            dict(path='structure.explicit', label='Explicit form (model: explicit)', type='textarea',
                 help='One section per line: name and bars.')]),
        dict(id='curve', label='Curves', help='Step 2 option: overall sound, activity and energy curves for the piece. '
             'None leaves the structure and everything after it as it was. A curve is chosen before the structure and '
             'the structure follows it.', fields=[
            sel('curve.curve', 'Curve', [('none', 'None'), ('auto', 'Auto (suits the form)'), ('random', 'Random'),
                                         ('explicit', 'Explicit (levels you write)')]
                + [(k, k.replace('_', ' ')) for k in list(CV.SONGS) + list(CV.SHAPES)],
                help='Song entries give levels by section name; shapes run across the piece. Free forms may take the shape\'s '
                     'edges as section boundaries.'),
            dict(path='curve.levels', label='Levels (curve: explicit)', type='textarea',
                 help='One line per section, such as [verse] sound 0.5 activity 0.3 -> 0.5. Levels run from 0 to 1; an arrow ramps across the section. '
                      '[verse 2] sets that one only. Leave out sound or activity and it follows the other.'),
            num('curve.glide', 'Glide (bars)', 0, 16, 1, help='Explicit levels: bars at the start of a section that move in from the section before. 0 steps straight to the new level.'),
            sel('curve.lead_in', 'Lead-ins', [('auto', 'Auto (verse builds to chorus, bridge dips)'), ('off', 'Off')],
                help='A short build or dip in the last bars before a rise in level. Bars and per-section overrides can be set in the script.'),
            sel('curve.balance', 'Balance', [('none', 'The entry\'s own')] + [(k, k.replace('_', ' ')) for k in CV.BALANCE],
                help='Splits the same energy between sound and activity.')]),
        dict(id='harmony', label='Harmony', help='Step 3: the engine chooses every chord. 0.5 reproduces the measured corpus behaviour.', fields=[
            sel('harmony.style', 'Style', [('song', 'Song (corpus phrases and cadences)'), ('loop', 'Loop (held chord loops)'), ('chart', 'Chart (your own chords)')],
                help='Loop: each new section repeats a short chord loop in the home key, one chord held for 2 to 4 bars. Chart: you write the chords. '
                     'The settings below that shape song harmony (chord lengths, interest, key changes, colour, borrowed chords) are then not used. Major, minor, dorian and mixolydian keys.'),
            dict(path='harmony.chart', label='Chord chart (style chart)', type='textarea',
                 help='Chords for each section, in bars: [verse] then Am4 F4 C2 G2. [verse 2] is for that occurrence only. A chart shorter than its section repeats to fill it. Slash chords (E/G#2) and Am:16 for long chords work. Section names come from the structure.'),
            sel('harmony.loop', 'Loop', [('auto', 'Auto (from the seed)')] + [(k, k.replace('_', ' ')) for k in H.LOOPS],
                help='Loop style only. Your own loop can be typed in the script, for example loop: "1:4 4:4 b7:2 1:2" (chord, then bars).'),
            sel('harmony.loop_sections', 'Loop in new sections', [('same', 'The same loop throughout'), ('vary', 'A different loop each')],
                help='Loop style only. Repeated sections always repeat their loop.'),
            sel('harmony.loop_colour', 'Loop colour', [('plain', 'Plain triads'), ('add9', 'add9'), ('sus2', 'sus2')],
                help='Loop style only.'),
            dict(path='harmony.rates', label='Chord lengths', type='multi', choices=RATES,
                 help='Which chord lengths the engine may use.'),
            rng('harmony.interest', 'Predictable … interesting'),
            sel('harmony.interest_contour', 'Interest across the piece', H.INTEREST_CONTOURS),
            rng('harmony.development', 'Development across repeats'),
            rng('harmony.harmonic_activity', 'Harmonic activity'),
            rng('harmony.stability', 'Stability'),
            rng('harmony.cadence_strength', 'Cadence strength'),
            rng('harmony.tonal_departure', 'Key changes'),
            rng('harmony.prepare_returns', 'Prepared returns'),
            rng('harmony.colour', 'Chord colour (sevenths, extensions)'),
            rng('harmony.mixture', 'Borrowed chords'),
            rng('harmony.modal_emphasis', 'Modal emphasis'),
            num('harmony.corpus_mix.billboard', 'Style mix: Billboard', 0, 100),
            num('harmony.corpus_mix.beatles', 'Style mix: Beatles', 0, 100),
            num('harmony.corpus_mix.jazz', 'Style mix: jazz', 0, 100)]),
        dict(id='pads', label='Pads', help='Two pads from the chord\'s 1st, 3rd and 5th, changing only when the chord changes.',
             fields=pad_fields('pad2', True) + pad_fields('pad3', False)),
        dict(id='orchestration', label='Density plan', help='One shared plan (levels 1-5) for pads, bass and lines.', fields=[
            sel('orchestration.constant', 'Constant pad', [('pad2', '2-note pad'), ('pad3', '3-note pad')]),
            sel('orchestration.contour', 'Shape', [('role', 'Follow section roles'), ('rising', 'Rising'), ('arch', 'Arch'), ('flat', 'Flat'),
                                          ('curve', 'Follow the energy curve (needs a curve)'),
                                          ('curve_split', 'Follow sound and activity separately (needs a curve)')],
                help='"Energy" sets each phrase\'s level from the mean energy of its bars. "Sound and activity separately" gives pads and line participation the sound curve, and bass, sequencers, drums and line density the activity curve. Choose a curve in the Curves menu first.'),
            rng('orchestration.randomness', 'Randomness'),
            rng('orchestration.phrase_changes', 'Changes at phrase starts', help='0 = only at section starts.'),
            num('orchestration.low', 'Lowest level', 1, 5),
            num('orchestration.velocity_step', 'Velocity change per level', 0, 12),
            txt('orchestration.seed', 'Seed')]),
        dict(id='bass', label='Bass (960)', help='Moog 960-style sequencer bass for the Model D.', fields=[
            flag('bass.enabled', 'Include'),
            num('bass.length', 'Pattern length (steps)', 3, 16, help='Odd lengths drift against the bar.'),
            sel('bass.grid', 'Step', [('8', 'Quavers'), ('16', 'Semiquavers')]),
            rng('bass.gate', 'Gate length', 0.1, 0.9),
            sel('bass.transpose', 'Transposition', [('fitted', 'Fitted to chord and scale'), ('strict', 'Strict (keep intervals)')]),
            sel('bass.reset', 'Pattern restarts', [('section', 'At each section'), ('phrase', 'At each phrase'), ('never', 'Never')]),
            rng('bass.mutation', 'Gradual change'),
            num('bass.low', 'Lowest note (MIDI)', 12, 72), num('bass.high', 'Highest note (MIDI)', 12, 84),
            txt('bass.seed', 'Seed')]),
        dict(id='lines', label='Lines', help='Tenor and alto guide-tone lines and a descant, written phrase by phrase.', fields=[
            flag('lines.enabled', 'Include'), txt('lines.seed', 'Seed')]
            + line_fields('tenor', 'Tenor') + line_fields('alto', 'Alto') + line_fields('descant', 'Descant')),
        dict(id='density', label='Density filter', help='Keep only a share of the notes in pads, lines and sequencers (the constant pad is exempt). Sequencers lose whole pattern steps; the mode does not apply to them.', fields=[
            num('density.keep', 'Keep (%)', 0, 100),
            sel('density.mode', 'Mode', [('even', 'Even'), ('flatten', 'Flatten (busiest thinned most)'),
                                         ('contrast', 'Contrast (sparse thinned most)')]),
            num('density.parts.pad3', 'Keep: variable pad (%)', 0, 100),
            num('density.parts.tenor', 'Keep: tenor (%)', 0, 100),
            num('density.parts.alto', 'Keep: alto (%)', 0, 100),
            num('density.parts.descant', 'Keep: descant (%)', 0, 100),
            rng('density.randomness', 'Randomness'),
            txt('density.seed', 'Seed')]),
        dict(id='live', label='Live Session export', help='The app always writes both exports. Arrange: one whole-song MIDI file per part, all from bar 1. Session: one clip per part per section (one scene per section), plus scene files and a launch sheet. These settings shape the Session clips: what happens to a note that is still sounding when its section ends.', fields=[
            sel('live.boundary', 'Notes crossing a section boundary', [('carry', 'Carry (restated at the start of the next clip)'), ('cut', 'Cut at the bar line'), ('trim', 'Trim (end just before the bar line)')],
                help='Drums are cut by default; set per part in the script under live.per_part.'),
            num('live.min_remainder_beats', 'Shortest remainder to carry (beats)', 0, 16, 0.25),
            rng('live.carry_velocity', 'Carried note velocity (share of the original)'),
            num('live.trim_gap_ticks', 'Trim gap (ticks)', 0, 240),
            flag('live.program_change', 'Program change at the start of each clip', 'Off by default: a program change at every clip launch switches the patch on a hardware synth.'),
            flag('live.expression', 'Expression (CC11) at the start of each clip', 'Off by default.'),
            flag('live.anchor', 'End anchor in each clip', 'A centred pitch wheel on the last tick keeps every clip exactly one section long.'),
            flag('live.conductor', 'Tempo, meter and key in each clip'),
            flag('live.empty_clips', 'Write empty clips for silent parts', 'On keeps every part folder at one file per section, so dragging a folder onto a track lines up.'),
            flag('live.scene_files', 'Scene files (all parts of one section)')]),
        dict(id='rhythm', label='Rhythmic counterpoint', help='Four voices composed rhythm first, then given pitch. '
             'Evolves independently of the other families.', fields=[
            flag('rhythm.enabled', 'Include'),
            sel('rhythm.voices', 'Voices', [(1, '1'), (2, '2'), (3, '3'), (4, '4')], help='How many voice parts to write (voices 1 to 3 by default).'),
            sel('rhythm.follow', 'Harmony', [('chords', 'Follow the chords'), ('static', 'Static (home key)')]),
            sel('rhythm.grid', 'Onsets on', [('4', 'Crotchets'), ('8', 'Quavers'), ('16', 'Semiquavers')]),
            sel('rhythm.shortest', 'Shortest note', [('4', 'Crotchet'), ('8', 'Quaver'), ('16', 'Semiquaver')]),
            num('rhythm.conventionality', 'Conventionality', 0, 100, help='How strongly onsets favour strong beats.'),
            num('rhythm.interdependence', 'Interdependence', 0, 100, help='Voices avoid each other; cycles offset.'),
            sel('rhythm.evolution', 'Evolution', [('coordinated', 'Coordinated (one thins as another fills)'),
                                                  ('independent', 'Independent drift'), ('steady', 'Steady')]),
            num('rhythm.window', 'Bars between changes', 1, 32), num('rhythm.cycle', 'Bars per cycle', 2, 256),
            num('rhythm.repetition', 'Repetition', 0, 100, help='How closely returning sections keep rhythm and intervals.'),
            txt('rhythm.seed', 'Seed')]),
        dict(id='drum_machine', label='Drum Machine', help='Exact grid, a style bank, machine fills. Channel 10, '
             'General MIDI drum map (editable in the script).', fields=[
            flag('drums.machine.enabled', 'Include'),
            sel('drums.machine.style', 'Style', [('berlin', 'Berlin (semiquaver hats)'), ('synthpop', 'Synth-pop'),
                                                 ('motorik', 'Motorik'), ('four', 'Four on the floor'),
                                                 ('halftime', 'Half-time'), ('pulse', 'Pulse (hats and rim only)')]),
            num('drums.machine.conclusiveness', 'Conclusiveness', 0, 100,
                help='High: downbeat, backbeat, crashes, fills, final hit. Low: ambient, unresolved.'),
            txt('drums.machine.seed', 'Seed')]),
        dict(id='drummer', label='Drummer', help='The same patterns played: timing feel, dynamics that build, ghost '
             'notes, fills. For Superior Drummer (core kit on the General MIDI map).', fields=[
            flag('drums.drummer.enabled', 'Include'),
            sel('drums.drummer.style', 'Style', [('motorik', 'Motorik'), ('berlin', 'Berlin'), ('synthpop', 'Synth-pop'),
                                                 ('four', 'Four on the floor'), ('halftime', 'Half-time'),
                                                 ('pulse', 'Pulse')]),
            rng('drums.drummer.feel', 'Feel', help='0 tight; 1 laid back (snare behind the beat).'),
            num('drums.drummer.conclusiveness', 'Conclusiveness', 0, 100),
            txt('drums.drummer.seed', 'Seed')]),
        dict(id='percussion', label='Percussion', help='Interlocking lanes (Euclidean, polymetric, chance); slow swells.',
             fields=[
            flag('drums.percussion.enabled', 'Include'),
            sel('drums.percussion.lanes', 'Lanes', [('shakers_rims', 'Shakers and rims'), ('metals', 'Metals'),
                                                     ('toms_hands', 'Toms and hand drums')]),
            num('drums.percussion.conclusiveness', 'Conclusiveness', 0, 100),
            sel('drums.percussion.evolution', 'Density', [('plan', 'Follow the density plan'),
                                                           ('independent', 'Evolve independently')]),
            txt('drums.percussion.seed', 'Seed')]),
    ] + [dict(id=f'rhythm_{k}', label=f'Rhythm voice {i + 1}', fields=rhythm_voice_fields(k, f'Voice {i + 1}'))
         for i, k in enumerate(('v1', 'v2', 'v3', 'v4'))] + [dict(id=f'seq_{eid}', label=label, help=help + ' Follows the chords or stays static in the home key.',
              fields=seq_fields(eid, specific)) for eid, label, help, specific in SEQ_PANELS]
