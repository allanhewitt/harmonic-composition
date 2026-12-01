"""Ableton Live Session View export: one clip per part per section.

Each section of the piece is a scene (a row in Session View), each part is a track, and a scene's clips play in step
for exactly the length of the section. The whole-song files from midi_export.py (one file per part, all from bar 1)
are the Arrange export; this is the Session export. Both come from the same parts, so they always agree.

Written into `<stem>_live/`:
  parts/NN Part name/SS Section.mid    one clip per part per section, starting at tick 0, exactly one section long.
                                       A part that is silent in a section gets an empty clip, so every part folder holds one
                                       file per section and dragging a folder onto a track lines up (empty_clips: false skips it).
  scenes/SS Section.mid                every part of one section as a multitrack file, to create the tracks on first import
  <stem>_launch_sheet.md               scene order, start bar, bars, key, clips, boundary notes, set-up steps
  <stem>_live_manifest.json            the same for scripts, with every boundary note
and `<stem>_live.zip` beside that folder holds all of it with relative paths.

Program changes are left out of Session clips by default (program_change: false): every clip would send one when it
launches, which switches the patch on a hardware synth at each new section. CC11 (expression) at the start of each
clip is left out unless expression: true.

A Session clip cannot hold a note past its own end, and launching the next clip cuts what still sounds. The boundary
policy says what happens to a note that crosses a section boundary:
  carry  split at the bar line; the next clip restates the remainder from tick 0 (if at least min_remainder_beats
         remain), at carry_velocity times the original velocity. A note held across several boundaries is carried
         through each.
  cut    ends at the bar line and is not restated (the default for drums).
  trim   as cut, ending trim_gap_ticks early.
"""
import json
import re
import zipfile
from bisect import bisect_right
from pathlib import Path

import harmonic_engine as H
import midi_export as MX
import notation as N

VERSION = '0.1.0'
POLICIES = ('carry', 'cut', 'trim')
DEFAULTS = dict(enabled=False, boundary='carry', per_part={'drums': 'cut'}, min_remainder_beats=1.0, carry_velocity=0.85,
                trim_gap_ticks=30, anchor=True, program_change=False, expression=False, conductor=True, empty_clips=True, scene_files=True)


def check(cfg):
    """The live settings with the defaults filled in, or a plain error."""
    out = dict(DEFAULTS, **(cfg or {}))
    out['per_part'] = dict(DEFAULTS['per_part'], **((cfg or {}).get('per_part') or {}))
    if out['boundary'] not in POLICIES:
        raise ValueError(f"live.boundary is carry, cut or trim, not {out['boundary']!r}.")
    for who, pol in out['per_part'].items():
        if pol not in POLICIES:
            raise ValueError(f"live.per_part {who}: carry, cut or trim, not {pol!r}.")
    if not 0 <= float(out['carry_velocity']) <= 1:
        raise ValueError('live.carry_velocity is a share from 0 to 1.')
    if float(out['min_remainder_beats']) < 0 or int(out['trim_gap_ticks']) < 0:
        raise ValueError('live.min_remainder_beats and live.trim_gap_ticks cannot be negative.')
    return out


def policy_for(part, cfg):
    """A part's boundary policy: per_part by name, then id, then kind; otherwise the general one."""
    for key in (part['name'], part['id'], part.get('kind')):
        if key in cfg['per_part']:
            return cfg['per_part'][key]
    return cfg['boundary']


def clean(name):
    return re.sub(r'[^\w .()+-]', '_', str(name)).strip() or 'part'


def split_notes(part, spans, cfg, report, bt):
    """The notes of one part for every section: a list (one per span) of note dicts starting at the section's tick 0."""
    policy = policy_for(part, cfg)
    min_ticks = int(round(float(cfg['min_remainder_beats']) * H.PPQ))
    starts = [a for a, _ in spans]
    out = [[] for _ in spans]

    def add(k, on, off, n, vel):
        out[k].append(dict(start=on - spans[k][0], duration=off - on, pitch=n['pitch'], velocity=vel))

    def note_report(k, n, action, bar_tick, remainder):
        report.append(dict(part=part['name'], join=k + 1, bar=bar_tick // bt + 1, pitch=n['pitch'],
                           action=action, remainder_ticks=remainder))

    for n in part['notes']:
        on, off = n['start'], n['start'] + n['duration']
        k = bisect_right(starts, on) - 1
        cur, vel = on, n['velocity']
        while True:
            a, b = spans[k]
            if off <= b:
                add(k, cur, off, n, vel)
                break
            last = k + 1 >= len(spans)
            if policy == 'carry' and not last:
                add(k, cur, b, n, vel)
                remain = off - b
                if remain >= min_ticks:
                    note_report(k, n, 'carried', b, remain)
                    k += 1
                    cur = spans[k][0]
                    vel = max(1, min(127, round(n['velocity'] * float(cfg['carry_velocity']))))
                    continue
                note_report(k, n, 'cut (remainder too short)', b, remain)
                break
            if policy == 'trim':
                end = min(b, max(cur + 1, b - int(cfg['trim_gap_ticks'])))
                add(k, cur, end, n, vel)
                note_report(k, n, 'trimmed', b, off - b)
            else:
                add(k, cur, b, n, vel)
                note_report(k, n, 'cut', b, off - b)
            break
    return out


def write(result, doc, folder, stem, cfg=None, title='Harmonic composition'):
    """Write the Session clips, scene files, launch sheet, manifest and zip. Returns the list of paths."""
    cfg = check(cfg)
    folder = Path(folder)
    bt = H.bar_ticks(doc['meter'])
    secs = result['sections']
    keys = result['keys']
    spans = [(s['start'] * bt, (s['start'] + s['bars']) * bt) for s in secs]
    if not doc['parts']:
        raise ValueError('No parts to write: switch on at least one part in step 4.')
    names = [f"{s['identity']} {s['occurrence']}" for s in secs]
    report = []
    per_part = [split_notes(p, spans, cfg, report, bt) for p in doc['parts']]
    folder.mkdir(parents=True, exist_ok=True)
    paths, manifest_scenes = [], []
    heads = ([MX.clip_conductor(result, b - a, nm, keys[k]) for k, ((a, b), nm) in enumerate(zip(spans, names))]
             if cfg['conductor'] else [None] * len(spans))

    def track(i, k):
        p = dict(doc['parts'][i], notes=per_part[i][k])
        return MX.part_track(p, spans[k][1] - spans[k][0], anchor=cfg['anchor'], program=cfg['program_change'],
                             expression=cfg['expression'])

    for k, nm in enumerate(names):
        clips, sounding = [], 0
        for i, p in enumerate(doc['parts']):
            if not per_part[i][k] and not cfg['empty_clips']:
                continue
            d = folder / 'parts' / f"{i + 1:02d} {clean(p['name'])}"
            d.mkdir(parents=True, exist_ok=True)
            f = d / f'{k + 1:02d} {clean(nm)}.mid'
            f.write_bytes(MX.midi_file(([heads[k]] if heads[k] else []) + [track(i, k)]))
            paths.append(f)
            clips.append(str(f.relative_to(folder)).replace('\\', '/'))
            sounding += bool(per_part[i][k])
        scene_file = None
        if cfg['scene_files']:
            d = folder / 'scenes'
            d.mkdir(parents=True, exist_ok=True)
            f = d / f'{k + 1:02d} {clean(nm)}.mid'
            f.write_bytes(MX.midi_file(([heads[k]] if heads[k] else []) + [track(i, k) for i in range(len(doc['parts']))]))
            paths.append(f)
            scene_file = str(f.relative_to(folder)).replace('\\', '/')
        manifest_scenes.append(dict(index=k + 1, name=nm, start_bar=secs[k]['start'] + 1, bars=secs[k]['bars'], key=keys[k],
                                    clips=clips, sounding=sounding, scene_file=scene_file))
    manifest = folder / f'{stem}_live_manifest.json'
    manifest.write_text(json.dumps(dict(
        schema='gcl-live-export-0.1', writer_version=VERSION, title=title, tempo=doc['tempo'], meter=doc['meter'], ppq=H.PPQ,
        bars=doc['end_tick'] // bt, settings={k: v for k, v in cfg.items() if k != 'enabled'},
        parts=[dict(number=i + 1, id=p['id'], name=p['name'], kind=p.get('kind'), channel=p['channel'] + 1,
                    boundary=policy_for(p, cfg)) for i, p in enumerate(doc['parts'])],
        scenes=manifest_scenes, boundary_notes=report), indent=2))
    paths.append(manifest)
    sheet = folder / f'{stem}_launch_sheet.md'
    sheet.write_text(launch_sheet(result, doc, stem, title, names, keys, manifest_scenes, report, cfg), encoding='utf-8')
    paths.append(sheet)
    return paths


def launch_sheet(result, doc, stem, title, names, keys, scenes, report, cfg):
    bt = H.bar_ticks(doc['meter'])
    seed = result['settings'].get('seed')
    lines = [f'# {title}: Live launch sheet', '',
             f"{result['settings']['key']} · {doc['tempo']} bpm · {doc['meter']} · {doc['end_tick'] // bt} bars · "
             f"{len(names)} scenes · {len(doc['parts'])} parts. Seed {seed}. Resolved script: `{stem}_resolved.yaml`.", '',
             '## Scenes', '', '| Scene | Section | Start bar | Bars | Key | Clips | With notes | Carried in | Cut at end |', '|---|---|---|---|---|---|---|---|---|']
    for sc in scenes:
        k = sc['index'] - 1
        carried = sum(1 for r in report if r['action'] == 'carried' and r['join'] == k)
        cut = sum(1 for r in report if r['action'] != 'carried' and r['join'] == k + 1)
        lines.append(f"| {sc['index']} | {sc['name']} | {sc['start_bar']} | {sc['bars']} | {sc['key']} | {len(sc['clips'])} | {sc['sounding']} | {carried} | {cut} |")
    lines += ['', '## Tracks (in order)', '', '| No. | Part | Channel | Boundary policy |', '|---|---|---|---|']
    for i, p in enumerate(doc['parts']):
        lines.append(f"| {i + 1:02d} | {p['name']} | {p['channel'] + 1} | {policy_for(p, cfg)} |")
    lines += ['', '## Set-up in Live', '',
              '1. Import the first file in `scenes/` to create the tracks (one per part), then delete its clips if you prefer.',
              '2. Drop each part folder in `parts/` onto its track. The files fill consecutive scenes, one section per scene. A part that is silent in a section has an empty clip, so the rows stay aligned ("With notes" above counts the clips that sound).',
              '3. Select all clips and set Follow Action to Next, so each clip advances at the end of its section. Set the last scene to Stop.',
              '4. Name the scenes by hand (a MIDI file cannot carry names) from the table above.',
              '5. Stage two in Live: mute clips to thin the arrangement, duplicate scenes for variations, reorder scenes.', '',
              '## Boundary notes', '']
    if not report:
        lines.append('No note crosses a section boundary.')
    else:
        lines += ['| Part | Scene join | Bar | Pitch | Action | Remainder (ticks) |', '|---|---|---|---|---|---|']
        for r in report:
            lines.append(f"| {r['part']} | {r['join']} to {r['join'] + 1} | {r['bar']} | {r['pitch']} | {r['action']} | {r['remainder_ticks']} |")
    return '\n'.join(lines) + '\n'


def bundle(folder, zip_path):
    """One zip of the whole export, with paths relative to the export folder."""
    folder = Path(folder)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file():
                z.write(f, f.relative_to(folder).as_posix())
    return Path(zip_path)
