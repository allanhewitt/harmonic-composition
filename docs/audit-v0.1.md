# Audit v0.1: does the MIDI follow the curves?

`engine/audit.py` reads the MIDI a piece script produces and compares it with the targets the script resolves to: the
sound and activity curves, and the density plan built from them. It is read-only. It never changes a script or a file.

```sh
cd engine
python3 audit.py ../pieces/examples/chart_pop_song.yaml                    # build, export to a temporary folder, audit those files
python3 audit.py my_piece.yaml --midi path/to/my_piece_midi.zip            # audit files you already have (folder, zip or .mid)
python3 audit.py my_piece.yaml --json audit.json --csv bars.csv            # the full report, and the per-bar table
```

It needs a script with a curve (`curve: {curve: ...}`). Give it the Arrange files (whole-song MIDI, one file per part
or the combined file), not the Session clips. Use `orchestration.contour: curve_split` so the parts are built to follow
the curves; the audit warns if they are not.

## What it measures

Per bar, from the note on and note off times in the files (the generator's own note lists are not used):

| Measure | Meaning | Parts counted |
|---|---|---|
| S, sound | sustained notes: the sum of the lengths of the notes sounding in the bar, in bar lengths (three notes ringing all bar make S = 3) | pitched parts (drums only with `drums_in_sound`) |
| A, activity | note onsets in the bar | every part, drums included (`drums_in_activity`) |

S and A are turned into 0 to 1 values, S_norm and A_norm, then E = (S_norm + A_norm) / 2 and B = S_norm - A_norm, the same
definitions the curves use.

### The scale

By default each piece is measured against **its own range**. The audit rebuilds the piece four times with the sound and
activity curves held at 0 or 1 for every bar and no randomness in the density plan (`piece.build(cfg, curves=...)`),
exports the MIDI and measures it. The lowest sound and activity are the zero of the scale and the highest are the one.
This takes account of how many parts a piece has switched on: a fixed scale put an activity of 1.0 at 60 onsets per bar,
and a piece with nine sequencers sat above it for the whole song. Values can fall outside 0 to 1 when the music goes beyond
that range, and that is shown rather than clamped.

`--s-ref` and `--a-ref` give a fixed scale instead (the value that reads as 1, with 0 as 0).

The reference builds run with the script's participation rules, so the floor of the scale is the piece with its parts resting
and the ceiling the piece with every part in.

The four reference builds also give the **response table**: how far each family's sustained notes and onsets move when the
sound curve goes from 0 to 1 and when the activity curve does. A family that does not move does not follow that curve.

## What it reports

- **Sections:** for sound, activity and energy, the curve target, the plan (the density level of the phrases read as 0 to
  1, so the quantising is visible), the measurement and the residual (measurement minus target).
- **Agreement**, over phrase means (the plan moves at phrase starts): Pearson r, Spearman rho and the slope of
  measurement on target. These say whether the music rises and falls with the curve. They do not depend on the scale.
- **Errors** (sections): bias, MAE and RMSE of the residuals, and the same split into two stages: **curve > plan** (the density
  plan does not match the curve) and **plan > MIDI** (the parts do not match the plan). This says where a miss starts.
- **Ordering:** pairs of sections whose targets differ by at least `margin` (0.1) but whose measurements are the other way
  round, each marked with the stage where the order was lost (`plan` or `parts`).
- **Families:** how each family's section means correlate with the sound and with the activity curve.
- **Presence:** for each part, the share of the bars in which it sounds, by section, and its number of silent bars. A part
  with no silent bars is always in. With `participation` on, this is where to see parts entering and leaving.
- **Per bar** (CSV or JSON): all of the above at bar level.

## What it does not say

- It does not judge whether the music is good. A piece can follow its curves exactly and sound dull, or miss them and sound
  right. Residuals show where the realisation differs from what was asked, and the listening decides whether that matters.
- The range scale assumes the music should move in step with the target between its own floor and ceiling. A piece whose
  ceiling is musically weak still scores well against itself.
- Sustained notes and onsets are crude proxies for how full and how busy music sounds. Velocity, register and timbre are not
  measured.
- Pieces with few sections give few points for the agreement figures; read r and rho with that in mind.

## First readings (30 November 2026 examples, indicative)

`chart_pop_song` (80 bars): sound and activity follow the curves in direction (r 0.70 and 0.66), but the density plan lags
the curves because it moves one level per phrase. Chorus 1 activity: target 0.78, plan 0.50, measured 0.53. The 8-bar
outro: activity target 0.18, plan 0.50, measured 0.51. For activity, the plan accounts for more of the error than the
parts do (mean absolute error 0.17 curve to plan, 0.05 plan to MIDI); for sound the two are about equal (0.13 and 0.11).

`td_d_dorian_slow_evolution` (144 bars): activity follows less well (r 0.52). Seq Drift stays busy in the outro (29 onsets
per bar, against 11 in verse 1) although the activity plan averages level 2 there, so here the parts, not the plan, lose the order.

Response table, both pieces: pads follow the sound curve only; bass and sequencers follow the activity curve only; lines
follow both.
