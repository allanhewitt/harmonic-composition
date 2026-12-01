"""Participation: parts enter and leave as the sound or activity curve crosses a threshold.

The density plan sets how much each part plays. Participation sets WHETHER it plays: a part below its threshold rests,
so the arrangement itself follows the curve (a sequencer joins as the piece builds and drops out as it falls), instead of
every part sounding in every bar at a lower density.

A part is judged once per phrase, on the mean of its curve over that phrase. It enters when the mean reaches `enter` and
leaves when it falls below `exit` (by default `enter` minus the hysteresis, so a part on the border does not flicker).
While it is out, notes that start in the phrase are removed and a note that is still sounding at the phrase boundary is
cut there. While it is in, the part plays as the density plan says. The constant pad never rests.

Settings (script section `participation`, off by default):
  enabled     false
  mode        explicit: the rules under `parts`.   auto: the parts in `order` enter at evenly spaced values from
              `start` to `end` on the curve.
  curve       activity or sound: the curve the rules read (a rule can name its own).
  hysteresis  0-0.5: how far below `enter` a part leaves.
  parts       explicit mode, keyed by part id, part name or kind (seq, drums, bass, line, pad, voice; an id beats a name,
              a name beats a kind): {enter: 0.3, exit: 0.25, curve: activity}.
  order       auto mode: part ids, names or kinds in the order they enter. Empty means every sequencer in the order of
              the parts, then the drums.
  start, end  auto mode: where the first and the last part enter (0-1).

Parts that no rule names are left alone, bass and pads and lines included.
"""
import copy
import harmonic_engine as H
import orchestration as O

VERSION = '0.1.0'
DEFAULTS = dict(enabled=False, mode='explicit', curve='activity', hysteresis=0.05, parts={}, order=[], start=0.15, end=0.8)
MODES = ('explicit', 'auto')
CURVES = ('activity', 'sound')
KINDS = ('seq', 'drums', 'bass', 'line', 'pad', 'voice')


def check(settings):
    """The settings with defaults filled in, or a ValueError saying what is wrong."""
    s = dict(DEFAULTS, **(settings or {}))
    s['parts'] = dict(s.get('parts') or {})
    s['order'] = list(s.get('order') or [])
    if s['mode'] not in MODES:
        raise ValueError(f"participation.mode must be one of {', '.join(MODES)}.")
    if s['curve'] not in CURVES:
        raise ValueError(f"participation.curve must be one of {', '.join(CURVES)}.")
    if not 0 <= float(s['hysteresis']) <= 0.5:
        raise ValueError('participation.hysteresis must be between 0 and 0.5.')
    for k in ('start', 'end'):
        if not 0 <= float(s[k]) <= 1:
            raise ValueError(f'participation.{k} must be between 0 and 1.')
    if s['mode'] == 'auto' and float(s['start']) > float(s['end']):
        raise ValueError('participation.start must not be above participation.end.')
    for key, rule in s['parts'].items():
        if not isinstance(rule, dict) or 'enter' not in rule:
            raise ValueError(f"participation.parts.{key} needs an enter value, e.g. {{enter: 0.3}}.")
        extra = set(rule) - {'enter', 'exit', 'curve'}
        if extra:
            raise ValueError(f"participation.parts.{key}: unknown setting {', '.join(sorted(extra))}.")
        if not 0 <= float(rule['enter']) <= 1:
            raise ValueError(f'participation.parts.{key}.enter must be between 0 and 1.')
        if 'exit' in rule and not 0 <= float(rule['exit']) <= float(rule['enter']):
            raise ValueError(f'participation.parts.{key}.exit must be between 0 and its enter value.')
        if 'curve' in rule and rule['curve'] not in CURVES:
            raise ValueError(f"participation.parts.{key}.curve must be one of {', '.join(CURVES)}.")
    return s


def _matches(part, key):
    """How closely a rule key names a part: 3 for the id, 2 for the name, 1 for the kind, 0 for no match."""
    k = str(key).strip().lower()
    if k == part['id'].lower():
        return 3
    if k == part['name'].strip().lower():
        return 2
    if k == part['kind'].lower():
        return 1
    return 0


def _find(parts, key):
    hits = [p for p in parts if _matches(p, key)]
    if not hits:
        names = ', '.join(sorted({p['id'] for p in parts} | {p['kind'] for p in parts}))
        raise ValueError(f"participation names '{key}', which matches no part. Parts and kinds in this piece: {names}.")
    return hits


def rules_for(parts, cfg, constant):
    """The (enter, exit, curve) rule of every part that has one, keyed by part id."""
    out = {}
    if cfg['mode'] == 'explicit':
        for key, rule in cfg['parts'].items():
            for p in _find(parts, key):
                if p['id'] == constant:
                    if _matches(p, key) > 1:
                        raise ValueError(f"participation: {p['name']} is the constant pad and never rests.")
                    continue
                if p['id'] in out and out[p['id']]['rank'] > _matches(p, key):
                    continue
                enter = float(rule['enter'])
                out[p['id']] = dict(enter=enter, exit=round(float(rule.get('exit', max(0.0, enter - float(cfg['hysteresis'])))), 3),
                                    curve=rule.get('curve', cfg['curve']), rank=_matches(p, key))
    else:
        if cfg['order']:
            ordered = []
            for key in cfg['order']:
                ordered += [p for p in _find(parts, key) if p['id'] != constant and p not in ordered]
        else:
            ordered = [p for p in parts if p['kind'] == 'seq'] + [p for p in parts if p['kind'] == 'drums']
        n = len(ordered)
        for i, p in enumerate(ordered):
            enter = float(cfg['start']) if n == 1 else float(cfg['start']) + (float(cfg['end']) - float(cfg['start'])) * i / (n - 1)
            out[p['id']] = dict(enter=round(enter, 3), exit=round(max(0.0, enter - float(cfg['hysteresis'])), 3), curve=cfg['curve'], rank=0)
    for r in out.values():
        r.pop('rank')
    return out


def presence(series, bounds, total, rule):
    """For each phrase (start bar to the next start), whether the part is in: the mean of its curve over the phrase,
    entering at `enter` and leaving below `exit`."""
    flags, on = [], False
    for a, b in zip(bounds, bounds[1:] + [total]):
        seg = series[a:max(b, a + 1)]
        m = sum(seg) / len(seg)
        on = m >= (rule['exit'] if on else rule['enter'])
        flags.append(on)
    return flags


def apply(doc, result, settings, curves, constant='pad2'):
    """The parts document with the parts resting where their curve is below their threshold. `curves` holds the per-bar
    sound and activity curves (the script's, or an override); the original document is not changed."""
    cfg = check(settings)
    if not cfg['enabled']:
        return doc
    if not curves:
        raise ValueError("Participation needs the overall curves: choose one in the Curves menu (script: curve: {curve: ...}).")
    parts = doc['parts']
    rules = rules_for(parts, cfg, constant)
    bt = H.bar_ticks(doc['meter'])
    bounds = [b['bar'] for b in O.boundaries(result)]
    total = len(curves['sound'])
    flags = {pid: presence(curves[r['curve']], bounds, total, r) for pid, r in rules.items()}
    out = []
    for p in parts:
        if p['id'] not in rules:
            out.append(p)
            continue
        q = copy.deepcopy(p)
        spans = [(a * bt, (b * bt if b is not None else doc['end_tick']), f)
                 for a, b, f in zip(bounds, bounds[1:] + [None], flags[p['id']])]
        notes, kept = [], []
        for i, n in enumerate(q['notes']):
            k = next(i for i, s in enumerate(spans) if s[0] <= n['start'] < s[1])
            if not spans[k][2]:
                continue
            nxt = spans[k + 1] if k + 1 < len(spans) else None
            if nxt is not None and not nxt[2] and n['start'] + n['duration'] > spans[k][1]:
                n = dict(n, duration=spans[k][1] - n['start'])                       # cut at the boundary
            notes.append(n)
            kept.append(i)
        q['notes'] = notes
        if 'slides' in q:                                       # indices into the notes: map them to the notes kept
            slid = set(q['slides'])
            q['slides'] = [j for j, i in enumerate(kept) if i in slid]
        if isinstance(q.get('stats'), dict) and 'notes' in q['stats']:
            q['stats']['notes'] = len(notes)
        out.append(q)
    record = dict(version=VERSION, settings=cfg, rules=rules, phrases=bounds,
                  presence={pid: f for pid, f in flags.items()})
    return dict(doc, parts=out, participation=record)
