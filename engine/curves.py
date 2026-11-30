"""Curve library and curve plan (prototype, up to the proposed structure; no harmony).

Overall curves shape a piece before any part is written. Each runs 0 to 1 over the bars of the piece:

    sound        total sound: how much of the time something is sounding, across the parts
    activity     notes per phrase: how many onsets, across the parts
    energy       the summary of sound and activity (their mean for now)
    order        0 fragmented, syncopated, irregular  to  1 regular, metrical, repeating
    similarity   0 every part independent  to  1 parts as related as a section allows

The library holds named gestures. Each entry gives all four curves together (a bundle) and can be mixed:
one entry for everything, one entry per curve, or a chain of shapes across the piece.

    song entries   levels come from section names (verse, chorus ...), so they need the form first (form-led)
    shape entries  gestures on a 0 to 1 time axis. For free forms they also give hints for where sections
                   should change (shape-led): see hint_targets, used by composition_generator.generate_structure

Choosing a curve (see choose): None, 'auto' (the entry aligned with the form model, or a seeded pick of a
creative shape for free forms), 'random', an entry id, a dict with one entry per curve, or a chain list.

All levels, rates and shapes are DESIGN heuristics, not measured values. To be tuned by ear.
"""
import copy
import math
import random
import re

import orchestration as O

VERSION = '0.0.1'
CURVES = ('sound', 'activity', 'order', 'similarity')
FREE_FORMS = ('through_composed', 'evolving', 'modular', 'auto')


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def bump(t, centre, width):
    return math.exp(-((t - centre) / width) ** 2)


# ---------------------------------------------------------------------------------------------------------
# shape entries: energy(t, p), order(t, p, e), similarity(t, p, e), edges(p), random(rng)
# ---------------------------------------------------------------------------------------------------------
SHAPES = {}


def _shape(id, text, params, rand, energy, order, sim, edges):
    SHAPES[id] = dict(kind='shape', id=id, text=text, params=params, random=rand, energy=energy, order=order,
                      similarity=sim, edges=edges)


def _arch_energy(t, p):
    k = p['peak']
    s = math.sin(math.pi / 2 * t / k) if t < k else math.cos(math.pi / 2 * (t - k) / (1 - k))
    return 0.12 + 0.83 * s


_shape('ramp_up', 'one long rise; order falls as the energy builds',
       dict(curve=1.0, lead=0.05), lambda r: dict(curve=round(r.uniform(0.7, 1.8), 2), lead=0.05),
       lambda t, p: 0.1 + 0.85 * t ** p['curve'],
       lambda t, p, e: 0.8 - 0.5 * t,
       lambda t, p, e: 0.1 + 0.5 * t,
       lambda p: [])
_shape('ramp_down', 'one long fall; order rises as the energy settles',
       dict(curve=1.0, lead=0.05), lambda r: dict(curve=round(r.uniform(0.7, 1.8), 2), lead=0.05),
       lambda t, p: 0.95 - 0.85 * t ** p['curve'],
       lambda t, p, e: 0.3 + 0.5 * t,
       lambda t, p, e: 0.6 - 0.5 * t,
       lambda p: [])
_shape('slow_build', 'a slow convex build that arrives late',
       dict(curve=1.6, lead=0.04), lambda r: dict(curve=round(r.uniform(1.3, 2.2), 2), lead=0.04),
       lambda t, p: 0.1 + 0.75 * t ** p['curve'],
       lambda t, p, e: 0.75 - 0.35 * t,
       lambda t, p, e: 0.1 + 0.4 * t,
       lambda p: [])
_shape('arch', 'rises to a peak and returns; regular at the ends, looser at the peak',
       dict(peak=0.5, lead=0.04), lambda r: dict(peak=round(r.uniform(0.38, 0.62), 2), lead=0.04),
       _arch_energy,
       lambda t, p, e: 0.8 - 0.45 * e,
       lambda t, p, e: 0.1 + 0.5 * e,
       lambda p: [p['peak'], p['peak'] / 2, (1 + p['peak']) / 2])
_shape('arch_late', 'a long rise and a short fall; the peak comes late',
       dict(peak=0.72, lead=0.04), lambda r: dict(peak=round(r.uniform(0.65, 0.8), 2), lead=0.04),
       _arch_energy,
       lambda t, p, e: 0.8 - 0.45 * e,
       lambda t, p, e: 0.1 + 0.5 * e,
       lambda p: [p['peak'], p['peak'] / 2, (1 + p['peak']) / 2])
_shape('collapse', 'high and fragmented, then a fall into stillness and regularity',
       dict(at=0.55, lead=0.05), lambda r: dict(at=round(r.uniform(0.45, 0.7), 2), lead=0.05),
       lambda t, p: 0.9 if t < p['at'] else 0.08 + 0.82 * (1 - smooth((t - p['at']) / (0.95 - p['at']))),
       lambda t, p, e: 0.3 + 0.55 * smooth((t - p['at']) / (1 - p['at'])),
       lambda t, p, e: 0.5 * e,
       lambda p: [p['at'], (p['at'] + 0.95) / 2])
_shape('plateau', 'a quick rise, a long hold, a short fall',
       dict(rise=0.2, fall=0.8, lead=0.04), lambda r: dict(rise=round(r.uniform(0.12, 0.28), 2), fall=round(r.uniform(0.72, 0.88), 2), lead=0.04),
       lambda t, p: 0.12 + 0.73 * smooth(t / p['rise']) - 0.7 * smooth((t - p['fall']) / (1 - p['fall'])),
       lambda t, p, e: 0.75,
       lambda t, p, e: 0.4 * e,
       lambda p: [p['rise'], p['fall']])
_shape('plateau_broken', 'a long plateau broken once by a short drop',
       dict(drop=0.5, width=0.12, lead=0.04),
       lambda r: dict(drop=round(r.uniform(0.35, 0.65), 2), width=round(r.uniform(0.08, 0.16), 2), lead=0.04),
       lambda t, p: (0.12 + 0.73 * smooth(t / 0.15) - 0.7 * smooth((t - 0.85) / 0.15)) * (1 - 0.8 * bump(t, p['drop'] + p['width'] / 2, p['width'] / 2)) + 0.05 * bump(t, p['drop'] + p['width'] / 2, p['width'] / 2),
       lambda t, p, e: 0.75 - 0.4 * (1 - e),
       lambda t, p, e: 0.4 * e,
       lambda p: [p['drop'], p['drop'] + p['width'], 0.15, 0.85])
_shape('cycle', 'repeated rises and falls, each a little stronger; order breathes against the energy',
       dict(cycles=3, lead=0.06), lambda r: dict(cycles=r.choice([2, 3, 4, 5]), lead=0.06),
       lambda t, p: clamp(0.45 + (0.22 + 0.2 * t) * math.sin(2 * math.pi * p['cycles'] * t - p.get('phase', math.pi / 2))),
       lambda t, p, e: 0.9 - 0.7 * e,
       lambda t, p, e: 0.3,
       lambda p: sorted([i / p['cycles'] for i in range(1, p['cycles'])], key=lambda x: abs(x - 0.5)))
_shape('terraces', 'level steps up, each held',
       dict(steps=4, lead=0.03), lambda r: dict(steps=r.choice([3, 4, 5, 6]), lead=0.03),
       lambda t, p: 0.2 + 0.75 * min(int(t * p['steps']), p['steps'] - 1) / (p['steps'] - 1),
       lambda t, p, e: 0.7,
       lambda t, p, e: 0.1 + 0.5 * e,
       lambda p: sorted([i / p['steps'] for i in range(1, p['steps'])], key=lambda x: abs(x - 0.5)))
_shape('two_peaks', 'two peaks of different strength with a valley between',
       dict(a=0.28, b=0.78, lead=0.04),
       lambda r: dict(a=round(r.uniform(0.2, 0.35), 2), b=round(r.uniform(0.7, 0.85), 2), lead=0.04),
       lambda t, p: 0.12 + 0.8 * max(bump(t, p['a'], 0.12), 0.9 * bump(t, p['b'], 0.1)),
       lambda t, p, e: 0.65 - 0.35 * e,
       lambda t, p, e: 0.2 + 0.4 * e,
       lambda p: [(p['a'] + p['b']) / 2, p['a'] - 0.12, p['b'] - 0.1, p['b'] + 0.1])
_shape('inverted_arc', 'starts and ends high with a valley in the middle',
       dict(depth=0.7, lead=0.04), lambda r: dict(depth=round(r.uniform(0.5, 0.8), 2), lead=0.04),
       lambda t, p: 0.85 - p['depth'] * math.sin(math.pi * t),
       lambda t, p, e: 0.4 + 0.4 * (1 - e),
       lambda t, p, e: 0.5 - 0.3 * (1 - e),
       lambda p: [0.3, 0.7])

# ---------------------------------------------------------------------------------------------------------
# song entries: a level for every section from its name and occurrence; the four curves follow the level
# ---------------------------------------------------------------------------------------------------------
SONGS = {
    'song_role': dict(kind='song', id='song_role', text='level by section name (verse low, chorus high); repeats return to the same level'),
    'song_aaba': dict(kind='song', id='song_aaba', text='A sections moderate, B lifts, the last A settles'),
    'song_lift': dict(kind='song', id='song_lift', text='level by section name, with the last chorus lifted'),
    'song_cycle': dict(kind='song', id='song_cycle', text='alternate sections low and high, each swing a little wider'),
}
ENTRIES = dict(SONGS, **SHAPES)
CREATIVE = list(SHAPES)

# the entry aligned with each form model, and the others offered beside it
DEFAULT_BY_MODEL = dict(verse_chorus='song_role', aaba='song_aaba', arch='arch', evolving='slow_build', cyclic='song_cycle')
ALTERNATIVES = dict(verse_chorus=['song_lift'], aaba=['plateau'], arch=['arch_late'],
                    evolving=['ramp_down', 'plateau_broken'], cyclic=['cycle', 'terraces'])


def offered(model):
    """Entry ids to show for a form model, the aligned default first. Free forms have no default: the creative range."""
    first = DEFAULT_BY_MODEL.get(model)
    if first is None:
        return list(CREATIVE)
    return [first] + ALTERNATIVES.get(model, [])


def section_levels(entry, rows):
    """Energy level per section for a song entry."""
    n = len(rows)
    if entry == 'song_cycle':
        return [0.45 + (0.12 + 0.2 * i / max(1, n - 1)) * (1 if i % 2 else -1) for i in range(n)]
    if entry == 'song_aaba':
        out = []
        for i, s in enumerate(rows):
            if s['identity'] == 'B':
                out.append(0.7)
            else:
                out.append(0.4 + (0.05 if s['occurrence'] == 2 else 0.0) - (0.05 if i == n - 1 else 0.0))
        return out
    levels = [O.contour_value('role', s, i, n) for i, s in enumerate(rows)]
    if entry == 'song_lift':
        last = max((i for i, s in enumerate(rows) if s['identity'].lower() == 'chorus'), default=None)
        if last is not None:
            levels[last] = min(0.95, levels[last] + 0.12)
    return levels


# lead-ins: the last bars of a section prepare the next one. Activity leads, sound follows on the downbeat.
LEAD_DEFAULTS = {('verse', 'chorus'): ('build', 2), ('bridge', 'chorus'): ('dip', 1)}
LEAD_ENTRIES = ('song_role', 'song_lift')          # on by default for these; off elsewhere
LEAD_MIN_RISE = 0.15                                # only boundaries that rise this much get a default lead-in
SOUND_SHARE = 0.3                                   # the part of a build that sound takes up before the downbeat
DIP = dict(sound=0.15, activity=0.1)


def lead_in_for(entry, setting):
    """Plain, serialisable lead-in setting: None (off), or dict(bars, overrides).

    setting: 'auto' (on for the song entries that have section roles, off for the rest), 'off', 'on' or a number of
    bars for the default builds, or a dict {'bars': n, 'overrides': {section position: 'none' | 'build:2' | 'dip:1'}}
    where the position is that of the section being led into.
    """
    if setting in (None, 'off', False, 0):
        return None
    if setting == 'auto':
        return dict(bars=None, overrides={}) if entry in LEAD_ENTRIES else None
    if setting in ('on', True):
        return dict(bars=None, overrides={})
    if isinstance(setting, int):
        return dict(bars=setting, overrides={})
    if isinstance(setting, dict):
        return dict(bars=setting.get('bars'), overrides={int(k): v for k, v in setting.get('overrides', {}).items()})
    raise ValueError(f'Unknown lead_in {setting!r}. Use auto, on, off, a number of bars or a dict.')


def _lead_plan(rows, levels, lead):
    """{section position: (mode, bars)} for the sections that are led into."""
    plan = {}
    for i in range(1, len(rows)):
        key = (rows[i - 1]['identity'].lower(), rows[i]['identity'].lower())
        mode, bars = LEAD_DEFAULTS.get(key, (None, 0))
        if mode and levels[i] - levels[i - 1] < LEAD_MIN_RISE:
            mode, bars = None, 0
        if mode == 'build' and lead.get('bars'):
            bars = lead['bars']
        ov = lead['overrides'].get(i)
        if ov is not None:
            if ov == 'none':
                mode, bars = None, 0
            else:
                m, _, b = ov.partition(':')
                if m not in ('build', 'dip'):
                    raise ValueError(f'Unknown lead-in {ov!r}. Use none, build:N or dip:N.')
                mode, bars = m, int(b or 1)
        if mode:
            prev = rows[i - 1]
            bars = min(bars, prev['bars'] // 4 or 1 if prev['bars'] >= 2 else 0, prev['phrases'][-1] if prev['phrases'] else prev['bars'])
            if bars > 0:
                plan[i] = (mode, bars)
    return plan


def song_bars(entry, rows, total, rate=0.75, lead=None):
    """Per-bar curves for a song entry: terraced, each section approaching its level quickly, with optional lead-ins."""
    levels = section_levels(entry, rows)
    e, v = [], levels[0]
    for s, lv in zip(rows, levels):
        for _ in range(s['bars']):
            v += (lv - v) * rate
            e.append(v)
    e = e[:total]
    es, ea = list(e), list(e)
    if lead:
        for i, (mode, n) in _lead_plan(rows, levels, lead).items():
            end = rows[i - 1]['start'] + rows[i - 1]['bars']
            for k in range(n):
                b = end - n + k
                if b < 0 or b >= len(e):
                    continue
                if mode == 'build':
                    w = (k + 1) / (n + 1)
                    ea[b] = e[b] + (levels[i] - e[b]) * w
                    es[b] = e[b] + (levels[i] - e[b]) * w * SOUND_SHARE
                elif k == n - 1:
                    es[b] = e[b] - DIP['sound']
                    ea[b] = e[b] - DIP['activity']
    mean = [(a + b) / 2 for a, b in zip(es, ea)]
    return dict(sound=[clamp(0.2 + 0.7 * x) for x in es], activity=[clamp(x) for x in ea],
                order=[clamp(0.75 + 0.1 * x) for x in mean], similarity=[clamp(0.1 + 0.5 * x) for x in mean])


def shape_values(entry, t, p):
    s = SHAPES[entry]
    e = s['energy'](t, p)
    a = s['energy'](clamp(t + p.get('lead', 0.04)), p)
    return dict(sound=clamp(e), activity=clamp(a), order=clamp(s['order'](t, p, e)), similarity=clamp(s['similarity'](t, p, e)))


def shape_bars(entry, p, total, t0=0.0, t1=1.0):
    """Per-bar curves for a shape entry sampled over the stretch t0 to t1 of the piece, shape time clamped to 0..1."""
    out = {c: [] for c in CURVES}
    for b in range(total):
        t = (b + 0.5) / total
        local = clamp((t - t0) / (t1 - t0))
        for c, v in shape_values(entry, local, p).items():
            out[c].append(v)
    return out


# ---------------------------------------------------------------------------------------------------------
# choosing
# ---------------------------------------------------------------------------------------------------------
def _params(entry, rng=None):
    if entry not in SHAPES:
        return {}
    return SHAPES[entry]['random'](rng) if rng else dict(SHAPES[entry]['params'])


# ---------------------------------------------------------------------------------------------------------
# explicit curves: sound and activity levels written by hand, section by section
# ---------------------------------------------------------------------------------------------------------
def _span(txt, what):
    """'0.4' or '0.3 -> 0.6' (a ramp across the section) as (start, end)."""
    parts = [x.strip() for x in re.split(r'->|\u2192', txt)]
    try:
        vals = [float(x) for x in parts]
    except ValueError:
        raise ValueError(f"{what} needs a number from 0 to 1, or a ramp such as 0.3 -> 0.6: {txt!r}")
    if len(vals) > 2 or any(not 0 <= v <= 1 for v in vals):
        raise ValueError(f"{what} needs one or two numbers from 0 to 1 (a ramp has two): {txt!r}")
    return (vals[0], vals[-1])


def parse_levels(text):
    """Levels per section from lines such as '[verse] sound 0.5 activity 0.3 -> 0.5' or '[verse 2] ...'.
    A heading with a name alone is used for every section of that name; with a number, for that one only.
    Leaving out sound or activity makes it follow the other. Returns a list of plain dicts."""
    out, seen = [], set()
    for raw in str(text or '').splitlines():
        line = re.sub(r'(^|\s)#.*$', '', raw).strip()
        if not line:
            continue
        m = re.match(r'\[([^\]]*)\]\s*(.*)$', line)
        if not m:
            raise ValueError(f"Start each line with a section heading such as [verse] or [verse 2]: {raw.strip()!r}")
        name = m[1].split()
        if not name or len(name) > 2 or (len(name) == 2 and not name[1].isdigit()):
            raise ValueError(f"Section headings look like [verse] or [verse 2]: [{m[1]}]")
        key = (name[0].lower(), int(name[1]) if len(name) == 2 else None)
        if key in seen:
            raise ValueError(f"[{m[1]}] appears twice in the levels.")
        seen.add(key)
        vals = {}
        for what, body in re.findall(r'(sound|activity)\s+([0-9.]+(?:\s*(?:->|\u2192)\s*[0-9.]+)?)', m[2]):
            vals[what] = _span(body, f'{what} in [{m[1]}]')
        rest = re.sub(r'(sound|activity)\s+[0-9.]+(?:\s*(?:->|\u2192)\s*[0-9.]+)?', '', m[2]).strip()
        if rest or not vals:
            raise ValueError(f"[{m[1]}] needs sound and/or activity levels, for example: sound 0.5 activity 0.3 -> 0.5"
                             + (f" (could not read {rest!r})" if rest else ''))
        sound = vals.get('sound') or vals['activity']
        activity = vals.get('activity') or vals['sound']
        out.append(dict(identity=key[0], occurrence=key[1], sound=list(sound), activity=list(activity)))
    if not out:
        raise ValueError("Curve 'explicit' needs levels: one line per section, such as [intro] sound 0.2 activity 0.1.")
    return out


def explicit_bars(rows, choice, total):
    """Per-bar sound and activity from the written levels. Each section ramps from its start level to its end level;
    the first `glide` bars of a section move in from the end of the one before, so levels do not jump."""
    levels = choice['levels']
    glide = int(choice.get('glide', 2))
    sound, activity = [], []
    prev = None
    for s in rows:
        lab = f"{s['identity']} {s['occurrence']}"
        entry = next((l for l in levels if l['identity'] == s['identity'].lower() and l['occurrence'] == s['occurrence']), None) \
            or next((l for l in levels if l['identity'] == s['identity'].lower() and l['occurrence'] is None), None)
        if entry is None:
            raise ValueError(f"The levels have no line for {lab}. Add [{s['identity']}] or [{lab}].")
        n = s['bars']
        for c, store in (('sound', sound), ('activity', activity)):
            a, b = entry[c]
            raw = [a + (b - a) * (k / (n - 1) if n > 1 else 0) for k in range(n)]
            if prev is not None and glide > 0:
                start = prev[c]
                for k in range(min(glide, n)):
                    raw[k] = start + (raw[k] - start) * (k + 1) / (glide + 1)
            store.extend(raw)
        prev = dict(sound=sound[-1], activity=activity[-1])
    sound, activity = sound[:total], activity[:total]
    mean = [(a + b) / 2 for a, b in zip(sound, activity)]
    return dict(sound=sound, activity=activity, order=[clamp(0.75 + 0.1 * x) for x in mean],
                similarity=[clamp(0.1 + 0.5 * x) for x in mean])



def _pick(model, how, rng, names):
    """One entry id and its parameters from 'auto', 'random' or an id."""
    if how == 'auto':
        if model == 'explicit' and names:
            known = sum(1 for n in names if n.lower() in O.ROLE_TARGET)
            entry = 'song_role' if known * 2 >= len(set(names)) else rng.choice(CREATIVE)
        else:
            entry = DEFAULT_BY_MODEL.get(model) or rng.choice(CREATIVE)
        return entry, _params(entry, rng if entry in CREATIVE and model not in DEFAULT_BY_MODEL else None)
    if how == 'random':
        entry = rng.choice(CREATIVE)
        return entry, _params(entry, rng)
    if how not in ENTRIES:
        raise ValueError(f'Unknown curve {how!r}. Choose from: auto, random, {", ".join(ENTRIES)}.')
    return how, _params(how)


def choose(model, setting, seed, names=None, lead_in='auto', balance=None, levels=None, glide=2):
    """Resolve a curve setting to a plain, serialisable choice (or None for no curve).

    setting: None or 'none'; 'auto'; 'random'; an entry id; 'explicit' (levels written by hand, see parse_levels); a dict with an entry (or 'auto' or 'random') per curve
    such as {'sound': 'plateau', 'activity': 'arch'} (missing curves follow 'auto'); or a chain: a list of
    {'entry': id, 'share': fraction} for shape entries, in order across the piece.
    """
    if setting in (None, 'none', False):
        return None
    if setting == 'explicit':
        parsed = parse_levels(levels)
        if not isinstance(glide, (int, float)) or isinstance(glide, bool) or glide < 0:
            raise ValueError('glide is a number of bars, 0 or more.')
        return dict(version=VERSION, mode='explicit', entries={c: 'explicit' for c in CURVES}, chain=None, params={},
                    seed=seed, shape_led=False, edges=[], lead_in='off', balance=check_balance(balance),
                    levels=parsed, glide=int(glide))
    rng = random.Random(f'curve:{seed}:{model}')
    params, chain, entries = {}, None, None
    if isinstance(setting, list):
        items = [(x['entry'], float(x.get('share', 1))) if isinstance(x, dict) else (x[0], float(x[1])) for x in setting]
        if len(items) < 2:
            raise ValueError('A chain needs at least two shapes.')
        total = sum(s for _, s in items)
        chain = []
        for entry, share in items:
            if entry not in SHAPES:
                raise ValueError(f'A chain takes shape entries only; {entry!r} is not one.')
            chain.append(dict(entry=entry, share=round(share / total, 4)))
            params[entry] = params.get(entry) or _params(entry)
        mode = 'chain'
    elif isinstance(setting, dict):
        unknown = set(setting) - set(CURVES)
        if unknown:
            raise ValueError(f'Unknown curves {sorted(unknown)}. Curves are {", ".join(CURVES)}.')
        entries = {}
        for c in CURVES:
            how = setting.get(c, 'auto')
            entry, p = _pick(model, how, rng, names)
            entries[c] = entry
            params[entry] = params.get(entry) or p
        mode = 'per_curve'
    else:
        entry, p = _pick(model, setting, rng, names)
        entries = {c: entry for c in CURVES}
        params[entry] = p
        mode = setting if setting in ('auto', 'random') else 'entry'
    primary = chain[0]['entry'] if chain else entries['sound']
    edges = []
    if chain:
        t0 = 0.0
        for seg in chain:
            edges += [t0 + e * seg['share'] for e in SHAPES[seg['entry']]['edges'](params[seg['entry']])]
            t0 += seg['share']
            if t0 < 0.999:
                edges.insert(0, t0)                   # the joins are the strongest edges
    elif primary in SHAPES:
        edges = SHAPES[primary]['edges'](params[primary])
    shape_led = model in FREE_FORMS and bool(edges)
    return dict(version=VERSION, mode=mode, entries=entries, chain=chain, params=params, seed=seed,
                shape_led=shape_led, edges=[round(e, 4) for e in edges] if shape_led else [], lead_in=lead_in,
                balance=check_balance(balance))


# ---------------------------------------------------------------------------------------------------------
# hints for the structure stage (shape-led)
# ---------------------------------------------------------------------------------------------------------
def hint_targets(edges, names, total):
    """Target length in bars for each section identity, from boundary edges (fractions of the piece, strongest first).

    k sections need k - 1 boundaries: the strongest edges are used, and any missing boundary is made by halving
    the longest stretch. Sections that repeat take the mean of their stretches. These are only targets: the
    structure stage still chooses lengths that satisfy its own constraints.
    """
    k = len(names)
    if not edges or k < 2:
        return {}
    cuts = []
    for x in edges:
        if 0.04 < x < 0.96 and all(abs(x - y) > 0.03 for y in cuts):
            cuts.append(x)
        if len(cuts) == k - 1:
            break
    cuts.sort()
    while len(cuts) < k - 1:
        b = [0.0] + cuts + [1.0]
        i = max(range(len(b) - 1), key=lambda i: b[i + 1] - b[i])
        cuts.append((b[i] + b[i + 1]) / 2)
        cuts.sort()
    b = [0.0] + cuts + [1.0]
    acc = {}
    for n, lo, hi in zip(names, b, b[1:]):
        acc.setdefault(n, []).append((hi - lo) * total)
    return {n: sum(v) / len(v) for n, v in acc.items()}


# ---------------------------------------------------------------------------------------------------------
# resolving the curves onto the structure that was proposed
# ---------------------------------------------------------------------------------------------------------
def _chain_bars(chain, params, total):
    joins, t = [], 0.0
    for seg in chain[:-1]:
        t += seg['share']
        joins.append(t)
    bounds = [0.0] + joins + [1.0]
    per_seg = [shape_bars(seg['entry'], params[seg['entry']], total, bounds[i], bounds[i + 1]) for i, seg in enumerate(chain)]
    w = max(1.0, 0.04 * total)
    out = {c: [] for c in CURVES}
    for b in range(total):
        pos = b + 0.5
        seg = next(i for i in range(len(chain)) if pos / total <= bounds[i + 1] + 1e-9)
        a, other = 0.0, seg
        for i, j in enumerate(joins):
            d = pos - j * total
            if abs(d) < w:
                a = smooth((d + w) / (2 * w))
                seg, other = i, i + 1
        for c in CURVES:
            out[c].append((1 - a) * per_seg[seg][c][b] + a * per_seg[other][c][b])
    return out


# ---------------------------------------------------------------------------------------------------------
# balance: how a given energy is split between sound and activity (sound minus activity, -1 to 1)
# ---------------------------------------------------------------------------------------------------------
BALANCE = {
    'neutral': dict(text='sound and activity equal', value=0.0),
    'sustained': dict(text='held notes and long chords: sound leads, activity follows', value=0.4),
    'busy': dict(text='short busy notes with gaps: activity leads, sound follows', value=-0.4),
    'sustained_to_busy': dict(text='slides from sustained to busy across the piece', ramp=(0.4, -0.4)),
    'busy_to_sustained': dict(text='slides from busy to sustained across the piece', ramp=(-0.4, 0.4)),
    'alternate': dict(text='sections alternate sustained and busy at the same energy', sections=[0.3, -0.3]),
}


def check_balance(setting):
    """None (the entry's own split), a balance id, a number from -1 to 1, or a list of numbers, one per section."""
    if setting in (None, 'none', False):
        return None
    if isinstance(setting, str):
        if setting not in BALANCE:
            raise ValueError(f'Unknown balance {setting!r}. Choose from: {", ".join(BALANCE)}.')
        return setting
    vals = setting if isinstance(setting, (list, tuple)) else [setting]
    if not vals or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and -1 <= v <= 1 for v in vals):
        raise ValueError('Balance takes an id, a number from -1 to 1, or a list of such numbers (one per section).')
    return list(vals) if isinstance(setting, (list, tuple)) else float(setting)


def balance_bars(setting, rows, total, rate=0.75):
    """Wanted balance for every bar (before it is limited by the energy at that bar)."""
    if isinstance(setting, str):
        e = BALANCE[setting]
        if 'value' in e:
            return [e['value']] * total
        if 'ramp' in e:
            a, b = e['ramp']
            return [a + (b - a) * (i + 0.5) / total for i in range(total)]
        setting = e['sections']
    if not isinstance(setting, list):
        return [float(setting)] * total
    out, v = [], setting[0]
    for i, s in enumerate(rows):
        target = setting[i % len(setting)]
        for _ in range(s['bars']):
            v += (target - v) * rate
            out.append(v)
    return out[:total]


def apply_balance(curves, wanted):
    """Re-split sound and activity around the same energy. The balance is limited where energy is near 0 or 1."""
    for i, w in enumerate(wanted):
        e = (curves['sound'][i] + curves['activity'][i]) / 2
        room = 2 * min(e, 1 - e)
        b = max(-room, min(room, w))
        curves['sound'][i] = e + b / 2
        curves['activity'][i] = e - b / 2
    return curves


def resolve(rows, choice, total):
    """Per-bar curves for the proposed structure, with a summary per section and the energy at every phrase start."""
    if choice is None:
        return None
    if choice.get('mode') == 'explicit':
        eb = explicit_bars(rows, choice, total)
        bars = {c: eb[c] for c in CURVES}
    elif choice['chain']:
        bars = _chain_bars(choice['chain'], choice['params'], total)
    else:
        cache, bars = {}, {}
        for c in CURVES:
            entry = choice['entries'][c]
            if entry not in cache:
                cache[entry] = song_bars(entry, rows, total, lead=lead_in_for(entry, choice.get('lead_in', 'off'))) if entry in SONGS else shape_bars(entry, choice['params'][entry], total)
            bars[c] = cache[entry][c]
    curves = {c: [clamp(x) for x in bars[c]] for c in CURVES}
    if choice.get('balance') is not None:
        apply_balance(curves, balance_bars(choice['balance'], rows, total))
    curves = {c: [round(x, 3) for x in v] for c, v in curves.items()}
    curves['energy'] = [round((s + a) / 2, 3) for s, a in zip(curves['sound'], curves['activity'])]
    curves['balance'] = [round(s - a, 3) for s, a in zip(curves['sound'], curves['activity'])]
    secs = []
    for s in rows:
        sl = slice(s['start'], s['start'] + s['bars'])
        row = dict(index=s['index'], identity=s['identity'], occurrence=s['occurrence'], start=s['start'], bars=s['bars'], phrases=list(s['phrases']))
        for c in list(CURVES) + ['energy', 'balance']:
            row[c] = round(sum(curves[c][sl]) / s['bars'], 3)
        secs.append(row)
    phrases = [dict(bar=b['bar'], section=b['section'], first=b['first'], energy=curves['energy'][b['bar']])
               for b in O.boundaries(dict(sections=rows))]
    return dict(version=VERSION, bars=total, curves=curves, sections=secs, phrases=phrases)


# ---------------------------------------------------------------------------------------------------------
# step 1 and 2 together, stopping at the proposed structure
# ---------------------------------------------------------------------------------------------------------
def propose(song=None, structure=None, curve='auto', variant=0, lead_in='auto', balance=None, levels=None, glide=2):
    """Song parameters, a curve choice, and a proposed structure. No harmony, no parts.

    Returns dict(song, structure, curve, plan). `curve` as in choose(); None gives the structure stage exactly as
    it is without curves. For free form models and shape entries the shape's edges are passed to the structure
    stage as hints; for fixed forms the form comes first and the curves are fitted to its sections.
    """
    import composition_generator as C
    import gcl_structure as G
    g = C.resolve_song(dict(C.SONG_DEFAULTS, **(song or {})))
    cfg = dict(C.STRUCTURE_DEFAULTS, **(structure or {}))
    names = None
    if cfg['model'] == 'explicit':
        names = [n for n, _ in G.parse_rows(cfg['explicit'])]
    choice = choose(cfg['model'], curve, g['seed'], names, lead_in, balance, levels, glide)
    if choice and choice['shape_led']:
        cfg['hints'] = choice['edges']
    rows, used = C.structure_with_target(g, cfg, variant)
    g = dict(g, length=used, length_target=g['length'])
    return dict(song=g, structure=rows, curve=choice, plan=resolve(rows, choice, used))


def summary(result):
    """Plain-text table of a proposal."""
    ch, plan = result['curve'], result['plan']
    g = result['song']
    lines = [f"{g['composition']} · {g['key']} · {g['tempo']} BPM · {g['meter']} · {g['length']} bars · seed {g['seed']}"]
    if ch is None:
        lines.append('curve: none (structure as the structure stage proposes it)')
    else:
        if ch['chain']:
            what = ' then '.join(f"{c['entry']} ({c['share']:.0%})" for c in ch['chain'])
        else:
            ids = sorted(set(ch['entries'].values()))
            what = ids[0] if len(ids) == 1 else ', '.join(f'{c} {e}' for c, e in ch['entries'].items())
        lines.append(f"curve: {what} [{ch['mode']}{', shape-led' if ch['shape_led'] else ', form-led'}]"
                     + (f", balance {ch['balance']}" if ch.get('balance') is not None else ''))
    lines.append(f"{'#':>2} {'section':<10}{'start':>6}{'bars':>5}  {'phrases':<14}" + ('sound activity energy balance order simil' if plan else ''))
    for i, s in enumerate(result['structure']):
        row = f"{i + 1:>2} {s['identity'] + ' ' + str(s['occurrence']):<10}{s['start'] + 1:>6}{s['bars']:>5}  {'+'.join(map(str, s['phrases'])):<14}"
        if plan:
            p = plan['sections'][i]
            row += f"{p['sound']:>5.2f} {p['activity']:>8.2f} {p['energy']:>6.2f} {p['balance']:>7.2f} {p['order']:>5.2f} {p['similarity']:>5.2f}"
        lines.append(row)
    return '\n'.join(lines)


def _num(x):
    try:
        return float(x)
    except ValueError:
        return x


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Propose a structure with a curve (no harmony).')
    ap.add_argument('--model', default='verse_chorus')
    ap.add_argument('--curve', default='auto', help="none, auto, random or an entry id")
    ap.add_argument('--length', default='96')
    ap.add_argument('--seed', default='7')
    ap.add_argument('--variant', type=int, default=0)
    ap.add_argument('--lead-in', default='auto', help='auto, on, off or a number of bars')
    ap.add_argument('--balance', default='none', help='none, an id, or a number from -1 to 1')
    a = ap.parse_args()
    lead = int(a.lead_in) if a.lead_in.isdigit() else a.lead_in
    print(summary(propose(dict(length=a.length, seed=a.seed), dict(model=a.model), a.curve, a.variant, lead, _num(a.balance))))
