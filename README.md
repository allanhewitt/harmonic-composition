# Harmonic Composition

A generator that writes long harmonic structures and the parts that sit on them, as source material to improvise over
and develop in Logic. The composer sets parameters; the machine makes every chord and note decision.

**Status:** Stage 1 complete; Stage 2 under way. Song, structure, harmony, pads, a shared density plan, a Moog 960-style bass,
three lines, a density filter, score engraving and MIDI files; ten sequencers (960, Euclidean, Polymetric, TB-303,
Turing, Metropolix, Marbles, René, Nodal, and Drift for slow harmony, off by default), each following the chords or static (Drift always follows them); and a rhythmic counterpoint family
(four voices, rhythm first, then Markov or step-pattern pitch); and a drum family (Drum Machine, Drummer for
Superior Drummer, Percussion). Pieces can also be written by hand as a script (structure, curves and chords) and
the program then builds only the parts: the **prompt to piece** workflow (30 November 2026). A one-page sheet
(sections, chords, sound and activity curves, density levels) and two Ableton Live exports (Arrange and Session) come
with every run. Line embellishments, per-section settings, curve-to-part rules and live MIDI are planned in
[docs/roadmap.md](docs/roadmap.md).

## Pipeline

| Step | What it does | Module |
| --- | --- | --- |
| 1 Song | Title, key (seven modes), tempo, meter, length target, seed | `composition_generator.py` |
| 2 Structure | Sections and phrases from nine form models; repeats keep their shape | `gcl_structure.py` (GCL Version One v0.3) |
| 3 Harmony | Chords from corpus-measured models (Billboard, Beatles, jazz); 0.5 settings reproduce measured behaviour | `harmonic_engine.py` |
| 4 Parts | Pads, density plan, bass, lines, sequencers, density filter | `parts.py`, `orchestration.py`, `bass960.py`, `lines.py`, `seqcore.py` + `seq960.py` + `seqengines.py` + `seqdrift.py` (via `sequencers.py`), `counterpoint.py`, `drums.py`, `thinning.py` |
| 5 Output | Score (LilyPond PDF), MIDI per part plus combined (Live Arrange), Live Session clips per section, one-page sheet, resolved script | `notation.py`, `midi_export.py`, `live_export.py`, `piece_sheet.py` |

A **piece script** (YAML) holds every setting. The web app builds the script from menus; the command line runs one directly.
Each run writes `<stem>_resolved.yaml` with every default filled in, so any result can be rebuilt exactly.

### Prompt to piece

Claude writes stages 1 to 3 (song, curves, structure, chords) in conversation from a short brief and saves a piece
script to `Pieces/`; the program realises it as parts. Scripts that write their own stages use `structure.model:
explicit`, `curve.curve: explicit` (sound and activity levels by section) and `harmony.style: chart`. See
[docs/piece-script-v0.1.md](docs/piece-script-v0.1.md) and the example `pieces/examples/td_d_dorian_slow_evolution.yaml`.
The procedure, style sheets and verdict log are kept in Dropbox (`Music_Vault/Composition/Generative Composition`).

One command from a script: `cd engine && python3 piece.py ../pieces/examples/td_d_dorian_slow_evolution.yaml --all`
(parts, sheet, MIDI zip and Live Session zip). In the app, Generate writes the same set.

### Participation

`participation:` in a script makes parts enter and leave as the sound or activity curve crosses a threshold, set per part or
spread automatically (off by default). See the Participation section of [docs/piece-script-v0.1.md](docs/piece-script-v0.1.md).

### Audit

`python3 audit.py script.yaml` (in `engine/`) builds a piece, reads back the MIDI it exports and compares it, bar by bar,
with the sound and activity curves and the density plan: residuals, correlation, section pairs in the wrong order, and
which part families follow which curve, and when each part is sounding. Read-only. See [docs/audit-v0.1.md](docs/audit-v0.1.md).

### Ableton Live

- **Arrange:** `<stem>_midi.zip`, one whole-song MIDI file per part, all from bar 1.
- **Session:** `<stem>_live.zip`, one clip per part per section (one scene per section), scene files, a launch sheet and a
  manifest. Drag each `parts/` folder onto its track, set Follow Action to Next, name the scenes from the launch sheet.
  Session clips carry no program change (so a hardware synth keeps its patch at every clip launch); `live.program_change: true`
  restores it. The Arrange files still start with one program change per part.

## Use on a Mac (MacBook and Mac Studio)

One-time setup on each Mac:

```sh
brew install lilypond poppler          # score engraving and page images (optional, MIDI works without)
git clone https://github.com/allanhewitt/harmonic-composition.git ~/Code/harmonic-composition
```

Then, whenever you want to compose:

```sh
~/Code/harmonic-composition/start.sh
```

The first run creates a private Python environment and installs the libraries; later runs start in a second or two.
The app opens in the browser at http://localhost:3000. Stop it with Ctrl-C.

Generation happens in a local folder on each Mac (`~/Library/Application Support/Harmonic Composition/Runs`), so it never
depends on Dropbox. Each finished run (score PDF, MIDI zip, resolved script) is then **copied** to
`Dropbox/Music_Vault/Composition/Generative Composition/Harmonic Composition/Runs`; if that copy fails the piece is still
there and the app shows a warning. Saved scripts go to `…/Harmonic Composition/Pieces`, so both Macs see the same
pieces. Folders can be changed with `HC_PIECES_DIR`, `HC_RUNS_DIR`, `HC_EXPORT_DIR` (empty turns the copy off) or
`HC_VAULT_DIR`.

To update a Mac to the latest version: `git pull` in the folder (or Pull in VS Code), then start as usual.

**VS Code:** open the folder; the Run and Debug panel has *Harmonic Composition app* (restarts itself when code changes)
and *Run piece script (current file)* for running an open `.yaml` script from the command line runner.
Run `./start.sh` once first so the `.venv` environment exists.

**Command line only:**

```sh
cd engine && ../.venv/bin/python piece.py ../pieces/examples/night_transit.yaml
```

Deploying to a server with Coolify is also possible ([docs/deployment-coolify.md](docs/deployment-coolify.md)) but not
needed for single-user use.

## Repository

```
engine/            the composition engine (plain modules, no web code)
app/server.py      FastAPI server: JSON API and the static front end
app/schema.py      menu definitions for the front end
app/static/        HTML, CSS and JavaScript (no framework, no build step)
pieces/examples/   example piece scripts
docs/              contracts (piece script, parts document), deployment, roadmap, reference tables
tests/             engine, parts, API tests (pytest)
```

## Tests

```sh
pip install -r requirements-dev.txt
python -m pytest -q tests
```

GitHub Actions runs the tests on every push and a container smoke test (build the image, start it, generate a piece with
score and MIDI) when the image or code changes.

## Evidence labels

Settings and rules are labelled in the code as MEASURED (from the corpus measurements, Experiments 37 and 38 and the
v0.5-v0.7 validations) or DESIGN (a choice not yet measured). The part generators in Stage 1 are DESIGN throughout.
