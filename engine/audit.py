"""Audit: does the MIDI the generator wrote follow the piece's sound and activity curves?

The check is read-only and works on the delivered MIDI, not on the generator's notes. It measures every bar of the
files, compares the measurements with the targets the script resolves to (the curves, and the density plan built from
them), and reports where the music drifts from what was asked.

Measures, per bar (all taken from note on and note off times):
  S  sound     sustained notes: the sum of the lengths of the notes sounding in the bar, in bar lengths (so a bar in which
               three notes ring all the way through has S = 3). Pitched parts only, unless `drums_in_sound` is set.
  A  activity  note onsets in the bar. Every part counts, drums included, unless `drums_in_activity` is cleared.
  Both are turned into 0-1 values against the piece's own range, found by rebuilding it with every curve at 0 and
  at 1 (a reference build, no randomness in the density plan): 0 is what its parts do at the lowest level and 1 what
  they do at the highest. S_norm and A_norm can fall outside 0-1 when the music goes beyond that range. E = (S_norm +
  A_norm) / 2 and B = S_norm - A_norm, the same definitions as the curves. `s_ref` and `a_ref` give fixed scales instead
  (the value that reads as 1, with 0 as 0), for comparing pieces or checking the method.
  The four reference builds also give a response table: how much each family's sustained notes and onsets move when
  the sound curve and when the activity curve go from 0 to 1. A family that does not move does not follow that curve.

Two layers of check, because a miss can have two causes:
  curve -> plan   the density plan (levels per phrase) does not follow the curve closely (quantising, the random walk)
  plan  -> MIDI   the parts do not follow the plan (a part is thin or busy at a given level)
So each section row carries the curve target, the plan's level read as 0-1, and the measurement.

Results that do not depend on the scale:
  r, rho    Pearson and Spearman correlation of the phrase means of the measurement with the target
  ordering  section pairs whose targets differ by at least `margin` but whose measurements are the other way round

Results that do (they assume the music moves in step with the target between the piece's own floor and ceiling): signed
residuals (measurement - target), bias, MAE, RMSE.

    python3 audit.py piece.yaml                       build, export to a temporary folder, audit those files
    python3 audit.py piece.yaml --midi folder|zip|file.mid
    python3 audit.py piece.yaml --json out.json --csv bars.csv
"""
import copy, csv, io, json, math, re, sys, tempfile, zipfile
from pathlib import Path
import midi_read as MR

VERSION = '0.1.0'

# s_ref and a_ref are only used for fixed scales; by default the scale is the piece's own range (see audit()).
DEFAULTS = dict(s_ref=None, a_ref=None, margin=0.1, drums_in_sound=False, drums_in_activity=True)
FAMILIES = ('pad', 'line', 'bass', 'seq', 'voice', 'drums', 'other')
PITCHED = ('pad', 'line', 'bass', 'seq', 'voice', 'other')
_NAME_FAMILY = (('pad', r'^pad\b'), ('bass', r'^bass\b'), ('seq', r'^seq\b'), ('voice', r'^voice\b'),
                ('line', r'\bline\b|^descant|^alto|^tenor'), ('drums', r'drum|percussion|kit|perc'))


def check(settings):
    s = dict(DEFAULTS, **(settings or {}))
    for k in ('s_ref', 'a_ref'):
        if s[k] is not None and s[k] <= 0:
            raise ValueError('The reference scales s_ref and a_ref must be positive.')
    if (s['s_ref'] is None) != (s['a_ref'] is None):
        raise ValueError('Give both s_ref and a_ref for a fixed scale, or neither for the piece\'s own range.')
    if not 0 <= s['margin'] <= 1:
        raise ValueError('margin must lie between 0 and 1.')
    return s


def family_of(name, channels=(), kinds=None):
    """The part's family: from the script's own part kinds when known, else from its name and channel."""
    if kinds and name in kinds:
        k = kinds[name]
        return k if k in FAMILIES else 'other'
    if 9 in channels:
        return 'drums'
    for fam, pat in _NAME_FAMILY:
        if re.search(pat, name.strip().lower()):
            return fam
    return 'other'


# ---------------------------------------------------------------------------------------------------------
# reading the MIDI
# ---------------------------------------------------------------------------------------------------------
def _files(source):
    """(name, bytes) for each MIDI file in a folder, a zip or a single file. A combined multitrack file wins over the
    per-part files, which hold the same notes."""
    source = Path(source)
    if source.is_dir():
        found = [(p.name, p.read_bytes()) for p in sorted(source.rglob('*.mid'))]
    elif source.suffix.lower() == '.zip':
        with zipfile.ZipFile(source) as z:
            found = [(n, z.read(n)) for n in sorted(z.namelist()) if n.lower().endswith('.mid')]
    elif source.suffix.lower() in ('.mid', '.midi'):
        found = [(source.name, source.read_bytes())]
    else:
        raise ValueError(f'Cannot read {source}: give a folder, a zip or a .mid file.')
    if not found:
        raise ValueError(f'No MIDI files found in {source}.')
    combined = [f for f in found if f[0].endswith('_all_parts.mid')]
    return combined or found


def load(source):
    """Read a MIDI folder, zip or file into one structure: ppq, meter, tempo, end_tick, markers and the parts (tracks
    that have notes), each with name, channel and notes. Files must agree on length, tempo and meter."""
    parts, head = [], None
    for fname, data in _files(source):
        m = MR.read(data)
        if head is None:
            head = m
        elif (m['ppq'], m['meter']) != (head['ppq'], head['meter']) or m['end_tick'] != head['end_tick']:
            raise ValueError(f'{fname} differs from the other files in length, meter or resolution: they are not '
                             f'one piece. For Session clips, audit the whole-song (Arrange) files.')
        parts += [dict(t, file=fname) for t in m['tracks'] if t['notes']]
    if not parts:
        raise ValueError('The MIDI files contain no notes.')
    return dict(ppq=head['ppq'], meter=head['meter'], tempo_bpm=head['tempo_bpm'], end_tick=head['end_tick'],
                markers=head['markers'], parts=parts)


# ---------------------------------------------------------------------------------------------------------
# measuring
# ---------------------------------------------------------------------------------------------------------
def bar_ticks(midi, fallback=None):
    if midi['meter']:
        num, den = midi['meter']
        return midi['ppq'] * 4 * num // den
    if fallback:
        return fallback
    raise ValueError('The MIDI has no time signature.')


def measure(midi, kinds=None, bt=None):
    """Per-bar measurements. Returns dict(bars, bar_ticks, parts, rows) where each part carries its family, sound[] and
    onsets[] and the rows hold the per-bar sums by family."""
    bt = bt or bar_ticks(midi)
    n = max(1, -(-midi['end_tick'] // bt))
    parts = []
    for t in midi['parts']:
        sound, onsets = [0.0] * n, [0] * n
        for start, end, _pitch, _vel, _ch in t['notes']:
            onsets[min(n - 1, start // bt)] += 1
            for k in range(start // bt, min(n - 1, (end - 1) // bt) + 1):
                lo, hi = max(start, k * bt), min(end, (k + 1) * bt)
                if hi > lo:
                    sound[k] += (hi - lo) / bt
        parts.append(dict(name=t['name'], family=family_of(t['name'], t['channels'], kinds), channels=t['channels'],
                          notes=len(t['notes']), sound=sound, onsets=onsets))
    return dict(bars=n, bar_ticks=bt, parts=parts)


def by_family(parts, key, n):
    out = {f: [0.0] * n for f in FAMILIES}
    for p in parts:
        for k, v in enumerate(p[key]):
            out[p['family']][k] += v
    return out


# ---------------------------------------------------------------------------------------------------------
# targets: what the script asks for
# ---------------------------------------------------------------------------------------------------------
def targets(cfg):
    """Build the piece from its script (deterministic) and return what it asks for: the per-bar curves, the sections,
    the phrase levels of the density plan, and the part kinds by name. Needs a curve in the script."""
    import piece
    ctx, result, doc, plan = piece.build(cfg)
    chosen = ctx.get('curve')
    if not chosen:
        raise ValueError("The script has no curve (curve: {curve: ...}). Without one there are no sound and activity "
                         "targets to audit against; add a curve, or use measure() on its own for the measurements.")
    return dict(curves=chosen['plan']['curves'], sections=chosen['plan']['sections'], plan=plan, result=result, doc=doc,
                top=(doc.get('orchestration') or {}).get('top', 5), kinds={p['name']: p['kind'] for p in doc['parts']})


def reference(cfg, bars, sound, activity, kinds=None):
    """Rebuild the piece with the sound and activity curves held at the given values (0 to 1) for every bar and no
    randomness in the density plan, export the MIDI and measure it. Everything else in the script is unchanged."""
    import piece
    import midi_export as MX
    c = copy.deepcopy(cfg)
    c['orchestration']['randomness'] = 0
    flat = dict(sound=[sound] * bars, activity=[activity] * bars, energy=[(sound + activity) / 2] * bars,
                balance=[sound - activity] * bars)
    ctx, result, doc, plan = piece.build(c, flat)
    with tempfile.TemporaryDirectory() as d:
        MX.write(result, doc, d, 'ref', title='reference')
        midi = load(d)
    return measure(midi, kinds, bar_ticks(midi))


def _totals(m, drums_in_sound, drums_in_activity):
    """Mean sustained notes per bar and mean onsets per bar over the piece: total and by family."""
    n = m['bars']
    fs, fo = by_family(m['parts'], 'sound', n), by_family(m['parts'], 'onsets', n)
    fam = {f: dict(S=_mean(fs[f]), A=_mean(fo[f])) for f in FAMILIES}
    S = sum(fam[f]['S'] for f in FAMILIES if f != 'drums' or drums_in_sound)
    A = sum(fam[f]['A'] for f in FAMILIES if f != 'drums' or drums_in_activity)
    return dict(S=S, A=A, families=fam)


def corners(cfg, bars, s, kinds=None):
    """The four reference builds: (sound, activity) = (0, 0), (1, 0), (0, 1), (1, 1)."""
    return {(a, b): _totals(reference(cfg, bars, a, b, kinds), s['drums_in_sound'], s['drums_in_activity'])
            for a in (0, 1) for b in (0, 1)}


def response(cor):
    """How far each family's sustained notes (S) and onsets (A) move when the sound curve goes from 0 to 1 and when the
    activity curve does (each averaged over the other curve's two settings), and where the family sits at (0, 0)."""
    out = []
    for fam in FAMILIES:
        g = lambda key, a, b: cor[(a, b)]['families'][fam][key]
        if not any(g(k, a, b) for k in ('S', 'A') for a in (0, 1) for b in (0, 1)):
            continue
        out.append(dict(family=fam, S0=_round(g('S', 0, 0), 2), A0=_round(g('A', 0, 0), 1),
                        S_by_sound=_round((g('S', 1, 0) + g('S', 1, 1) - g('S', 0, 0) - g('S', 0, 1)) / 2, 2),
                        S_by_activity=_round((g('S', 0, 1) + g('S', 1, 1) - g('S', 0, 0) - g('S', 1, 0)) / 2, 2),
                        A_by_sound=_round((g('A', 1, 0) + g('A', 1, 1) - g('A', 0, 0) - g('A', 0, 1)) / 2, 1),
                        A_by_activity=_round((g('A', 0, 1) + g('A', 1, 1) - g('A', 0, 0) - g('A', 1, 0)) / 2, 1)))
    return out


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def _pearson(a, b):
    ma, mb = _mean(a), _mean(b)
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va < 1e-12 or vb < 1e-12:
        return None                                   # one of the series is constant: no correlation to speak of
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r, i = [0.0] * len(xs), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _spearman(a, b):
    return _pearson(_ranks(a), _ranks(b))


def _fit(x, y):
    """Least-squares line y = a + b x: (intercept, slope), or None when x is constant."""
    mx, my = _mean(x), _mean(y)
    vx = sum((v - mx) ** 2 for v in x)
    if vx < 1e-12:
        return None
    b = sum((u - mx) * (v - my) for u, v in zip(x, y)) / vx
    return my - b * mx, b


def _errors(measured, target):
    d = [m - t for m, t in zip(measured, target)]
    return dict(bias=_mean(d), mae=_mean(abs(x) for x in d), rmse=math.sqrt(_mean(x * x for x in d)))


def _round(x, nd=3):
    return None if x is None else round(x, nd)


# ---------------------------------------------------------------------------------------------------------
# the audit
# ---------------------------------------------------------------------------------------------------------
def audit(cfg, midi, settings=None):
    """Audit `midi` (as returned by load) against the curves of the piece script `cfg` (merged, as piece.build takes it)."""
    s = check(settings)
    tg = targets(cfg)
    warnings = []
    if cfg['orchestration'].get('contour') not in ('curve', 'curve_split'):
        warnings.append(f"The script's density contour is '{cfg['orchestration'].get('contour')}', so the parts were not built to follow "
                        f"the curves: set orchestration.contour to curve_split (or curve) to make them the target.")
    bt = bar_ticks(midi)
    m = measure(midi, tg['kinds'], bt)
    n = m['bars']
    curves = tg['curves']
    if len(curves['sound']) != n:
        raise ValueError(f"The MIDI has {n} bars but the script's curves have {len(curves['sound'])}: these files are not "
                         f"from this script (or a different version of the generator built them).")
    fam_sound = by_family(m['parts'], 'sound', n)
    fam_on = by_family(m['parts'], 'onsets', n)
    pitched = [f for f in FAMILIES if f in PITCHED or s['drums_in_sound']]
    act_f = [f for f in FAMILIES if f != 'drums' or s['drums_in_activity']]
    S = [sum(fam_sound[f][k] for f in pitched) for k in range(n)]
    A = [sum(fam_on[f][k] for f in act_f) for k in range(n)]
    if s['s_ref'] is None:                             # the piece's own range, from the reference builds
        cor = corners(cfg, n, s, tg['kinds'])
        s_lo, s_hi = cor[(0, 0)]['S'], cor[(1, 1)]['S']
        a_lo, a_hi = cor[(0, 0)]['A'], cor[(1, 1)]['A']
        for what, lo_, hi_ in (('sustained notes', s_lo, s_hi), ('onsets', a_lo, a_hi)):
            if hi_ - lo_ < 1e-6:
                warnings.append(f"The piece's {what} do not change between curves at 0 and at 1, so there is no range to scale "
                                f"against: that measure is shown in raw units over 1.")
                hi_ = lo_ + 1.0
                if what == 'onsets':
                    a_hi = hi_
                else:
                    s_hi = hi_
        scale = dict(mode='range', s_lo=_round(s_lo, 2), s_hi=_round(s_hi, 2), a_lo=_round(a_lo, 1), a_hi=_round(a_hi, 1))
        resp = response(cor)
    else:
        s_lo, s_hi, a_lo, a_hi = 0.0, s['s_ref'], 0.0, s['a_ref']
        scale = dict(mode='fixed', s_lo=0, s_hi=s['s_ref'], a_lo=0, a_hi=s['a_ref'])
        resp = None
    sn = [(v - s_lo) / (s_hi - s_lo) for v in S]
    an = [(v - a_lo) / (a_hi - a_lo) for v in A]
    en = [(a + b) / 2 for a, b in zip(sn, an)]
    bn = [a - b for a, b in zip(sn, an)]
    # plan levels as 0-1 per bar
    lo, hi = 1, tg['top']
    plan_s, plan_a = [0.0] * n, [0.0] * n
    for k, p in enumerate(tg['plan']):
        end = tg['plan'][k + 1]['bar'] if k + 1 < len(tg['plan']) else n
        for b in range(p['bar'], end):
            sl, al = p.get('sound_level', p['level']), p.get('activity_level', p['level'])
            plan_s[b], plan_a[b] = (sl - lo) / max(1, hi - lo), (al - lo) / max(1, hi - lo)
    bars = []
    sec_of = [0] * n
    for sec in tg['sections']:
        for b in range(sec['start'], sec['start'] + sec['bars']):
            sec_of[b] = sec['index']
    for b in range(n):
        bars.append(dict(bar=b + 1, section=sec_of[b] + 1, S=_round(S[b]), A=A[b], sound=_round(sn[b]), activity=_round(an[b]),
                         energy=_round(en[b]), balance=_round(bn[b]), t_sound=curves['sound'][b], t_activity=curves['activity'][b],
                         t_energy=curves['energy'][b], t_balance=curves['balance'][b]))
    kinds = dict(sound=(sn, curves['sound'], plan_s), activity=(an, curves['activity'], plan_a),
                 energy=(en, curves['energy'], [(x + y) / 2 for x, y in zip(plan_s, plan_a)]),
                 balance=(bn, curves['balance'], [x - y for x, y in zip(plan_s, plan_a)]))
    sections = []
    for sec in tg['sections']:
        sl = slice(sec['start'], sec['start'] + sec['bars'])
        row = dict(index=sec['index'] + 1, name=f"{sec['identity']} {sec['occurrence']}", start=sec['start'] + 1, bars=sec['bars'])
        for k, (mm, tt, pp) in kinds.items():
            row[k] = dict(target=_round(_mean(tt[sl])), plan=_round(_mean(pp[sl])), measured=_round(_mean(mm[sl])),
                          residual=_round(_mean(mm[sl]) - _mean(tt[sl])))
        row['S_raw'], row['A_raw'] = _round(_mean(S[sl]), 2), _round(_mean(A[sl]), 1)
        sections.append(row)
    phrases = []                                      # the plan moves at phrase starts, so phrase means are the main series
    for sec in tg['sections']:
        b = sec['start']
        for ph in sec['phrases']:
            sl = slice(b, b + ph)
            phrases.append(dict(bar=b + 1, bars=ph, section=sec['index'] + 1,
                                **{k: dict(target=_mean(tt[sl]), measured=_mean(mm[sl])) for k, (mm, tt, _pp) in kinds.items()}))
            b += ph
    stats = {}
    for k, (mm, tt, pp) in kinds.items():
        pm = [p[k]['measured'] for p in phrases]
        pt = [p[k]['target'] for p in phrases]
        fit = _fit(pt, pm)
        stats[k] = dict(bars=_errors(mm, tt), sections=_errors([r[k]['measured'] for r in sections], [r[k]['target'] for r in sections]),
                        plan_vs_curve=_errors(pp, tt), midi_vs_plan=_errors(mm, pp),
                        r=_round(_pearson(pt, pm)), rho=_round(_spearman(pt, pm)),
                        slope=_round(fit[1]) if fit else None, intercept=_round(fit[0]) if fit else None)
        for sub in ('bars', 'sections', 'plan_vs_curve', 'midi_vs_plan'):
            stats[k][sub] = {a: _round(v) for a, v in stats[k][sub].items()}
    ordering = {k: _ordering(sections, k, s['margin']) for k in ('sound', 'activity', 'energy')}
    families = _families(sections, tg['sections'], fam_sound, fam_on, curves, n)
    present = [dict(name=p['name'], family=p['family'],
                    sections=[_round(_mean(1.0 if (p['sound'][b] > 0 or p['onsets'][b] > 0) else 0.0
                                          for b in range(sec['start'], sec['start'] + sec['bars'])), 2) for sec in tg['sections']],
                    silent_bars=sum(1 for b in range(n) if p['sound'][b] <= 0 and p['onsets'][b] == 0)) for p in m['parts']]
    return dict(version=VERSION, settings=s, piece=dict(title=cfg['piece'].get('title'), bars=n, meter=tg['doc']['meter'],
                tempo=cfg['piece'].get('tempo'), parts=[dict(name=p['name'], family=p['family'], notes=p['notes']) for p in m['parts']]),
                bars=bars, phrases=phrases, sections=sections, stats=stats, ordering=ordering, families=families, presence=present, scale=scale, response=resp, warnings=warnings)


def _ordering(sections, kind, margin):
    """Section pairs whose targets differ by at least `margin` and whose measurements are in the wrong order."""
    pairs = wrong = 0
    bad = []
    for i, a in enumerate(sections):
        for b in sections[i + 1:]:
            dt = a[kind]['target'] - b[kind]['target']
            if abs(dt) < margin:
                continue
            pairs += 1
            dm = a[kind]['measured'] - b[kind]['measured']
            if dm * dt <= 0:
                wrong += 1
                dp = a[kind]['plan'] - b[kind]['plan']
                bad.append(dict(higher_target=a['name'] if dt > 0 else b['name'], lower_target=b['name'] if dt > 0 else a['name'],
                                target_gap=_round(abs(dt)), measured_gap=_round(dm if dt > 0 else -dm),
                                plan_gap=_round(dp if dt > 0 else -dp),
                                cause='plan' if dp * dt <= 0 else 'parts'))     # the density plan already had the pair wrong, or the parts did
    return dict(pairs=pairs, wrong=wrong, agreement=_round(1 - wrong / pairs) if pairs else None, violations=bad)


def _families(sections, tsec, fam_sound, fam_on, curves, n):
    """How each family follows the curve that is meant to govern it: sound for the sustained families, activity for the
    onset families. Section means, correlation with the target (scale-free)."""
    out = []
    for fam in FAMILIES:
        s_series, a_series = fam_sound[fam], fam_on[fam]
        if not any(s_series) and not any(a_series):
            continue
        rows = []
        for sec in tsec:
            sl = slice(sec['start'], sec['start'] + sec['bars'])
            rows.append((_mean(s_series[sl]), _mean(a_series[sl]), _mean(curves['sound'][sl]), _mean(curves['activity'][sl])))
        out.append(dict(family=fam, S_mean=_round(_mean(s_series), 2), A_mean=_round(_mean(a_series), 1),
                        r_sound=_round(_pearson([r[2] for r in rows], [r[0] for r in rows])),
                        r_activity=_round(_pearson([r[3] for r in rows], [r[1] for r in rows])),
                        sections=[dict(S=_round(r[0], 2), A=_round(r[1], 1)) for r in rows]))
    return out


# ---------------------------------------------------------------------------------------------------------
# reports
# ---------------------------------------------------------------------------------------------------------
def _f(x, w=6, nd=2):
    return f"{'-':>{w}}" if x is None else f"{x:>{w}.{nd}f}"


def _scale_line(sc):
    how = "the piece's own range (reference builds with every curve at 0 and at 1)" if sc['mode'] == 'range' else 'fixed'
    return (f"Scale: {how}. Sound 0 = {sc['s_lo']:g} and 1 = {sc['s_hi']:g} sustained notes; "
            f"activity 0 = {sc['a_lo']:g} and 1 = {sc['a_hi']:g} onsets per bar.")


def text(rep):
    p, st = rep['piece'], rep['stats']
    L = [f"Audit of {p['title']}: {p['bars']} bars, {p['meter']}, {len(p['parts'])} parts with notes.",
         _scale_line(rep['scale']),
         '', 'Sections (target from the curve, plan from the density levels, measured from the MIDI; all 0-1):',
         f"{'#':>2} {'section':<12}{'bars':>4}  | {'sound':^26} | {'activity':^26} | {'energy':^19} |",
         f"{'':>2} {'':<12}{'':>4}  | {'tgt':>6}{'plan':>6}{'meas':>7}{'res':>7} | {'tgt':>6}{'plan':>6}{'meas':>7}{'res':>7} | {'tgt':>6}{'meas':>7}{'res':>6} |"]
    for r in rep['sections']:
        so, ac, en = r['sound'], r['activity'], r['energy']
        L.append(f"{r['index']:>2} {r['name']:<12}{r['bars']:>4}  | {_f(so['target'])}{_f(so['plan'])}{_f(so['measured'], 7)}{_f(so['residual'], 7)} | "
                 f"{_f(ac['target'])}{_f(ac['plan'])}{_f(ac['measured'], 7)}{_f(ac['residual'], 7)} | {_f(en['target'])}{_f(en['measured'], 7)}{_f(en['residual'], 6)} |")
    L += ['', 'Agreement (phrase means; r and rho do not depend on the scales) and errors (sections; scale dependent):',
          f"{'':<9}{'r':>6}{'rho':>6}{'slope':>7}{'bias':>7}{'MAE':>6}{'RMSE':>6}   {'curve>plan MAE':>15}{'plan>MIDI MAE':>15}   ordering"]
    for k in ('sound', 'activity', 'energy', 'balance'):
        s = st[k]
        o = rep['ordering'].get(k)
        ords = f"{o['pairs'] - o['wrong']}/{o['pairs']} pairs right" if o and o['pairs'] else ''
        L.append(f"{k:<9}{_f(s['r'])}{_f(s['rho'])}{_f(s['slope'], 7)}{_f(s['sections']['bias'], 7)}{_f(s['sections']['mae'])}{_f(s['sections']['rmse'])}"
                 f"   {_f(s['plan_vs_curve']['mae'], 15)}{_f(s['midi_vs_plan']['mae'], 15)}   {ords}")
    bad = [(k, v) for k in ('sound', 'activity', 'energy') for v in rep['ordering'][k]['violations']]
    if bad:
        L += ['', 'Section pairs in the wrong order (target gap at least the margin, measurement the other way; cause = where the order was lost, plan or parts):']
        for k, v in bad:
            L.append(f"  {k:<9}{v['higher_target']} should exceed {v['lower_target']} by {v['target_gap']:.2f}; plan gap {v['plan_gap']:+.2f}, "
                     f"measured gap {v['measured_gap']:+.2f}  [{v['cause']}]")
    L += ['', 'Families (section means; r with the curve that should govern them, scale free):',
          f"{'':<8}{'S':>7}{'A':>7}{'r sound':>9}{'r activity':>12}"]
    for f in rep['families']:
        L.append(f"{f['family']:<8}{_f(f['S_mean'], 7)}{_f(f['A_mean'], 7, 1)}{_f(f['r_sound'], 9)}{_f(f['r_activity'], 12)}")
    if rep.get('presence'):
        L += ['', 'Presence (share of the bars in which each part sounds, by section; a part that is never silent is always in):',
              f"{'':<16}" + ''.join(f"{r['name'][:7]:>8}" for r in rep['sections']) + '  silent bars']
        for p in rep['presence']:
            L.append(f"{p['name'][:15]:<16}" + ''.join(f"{x:>8.2f}" for x in p['sections']) + f"  {p['silent_bars']:>6}")
    if rep.get('response'):
        L += ['', 'Response to the curves (change when the curve goes from 0 to 1; sustained notes S, onsets per bar A):',
              f"{'':<8}{'S at 0':>7}{'A at 0':>7}{'S/sound':>9}{'S/activ':>9}{'A/sound':>9}{'A/activ':>9}"]
        for r in rep['response']:
            L.append(f"{r['family']:<8}{_f(r['S0'], 7)}{_f(r['A0'], 7, 1)}{_f(r['S_by_sound'], 9)}{_f(r['S_by_activity'], 9)}"
                     f"{_f(r['A_by_sound'], 9, 1)}{_f(r['A_by_activity'], 9, 1)}")
    if rep['warnings']:
        L += [''] + [f'Warning: {w}' for w in rep['warnings']]
    return '\n'.join(L)


def bars_csv(rep):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rep['bars'][0]))
    w.writeheader()
    w.writerows(rep['bars'])
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------------------------------------
def run(script, midi=None, settings=None):
    import piece
    cfg = piece.merge(piece.defaults(), piece.load(script))
    if midi is None:                                   # build and export, then read the files back
        with tempfile.TemporaryDirectory() as d:
            piece.render(cfg, d, 'audit', score=False, midi=True, live=False)
            return audit(cfg, load(Path(d) / 'audit_midi'), settings)
    return audit(cfg, load(midi), settings)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Audit a piece\'s MIDI against its sound and activity curves.')
    ap.add_argument('script', help='the piece script (or its _resolved.yaml)')
    ap.add_argument('--midi', help='folder, zip or .mid file of the whole-song (Arrange) MIDI; by default the script is built and exported')
    ap.add_argument('--json', help='write the full report as JSON')
    ap.add_argument('--csv', help='write the per-bar table as CSV')
    ap.add_argument('--s-ref', type=float, help="fixed scale: sustained notes that read as 1 (with --a-ref); default is the piece's own range")
    ap.add_argument('--a-ref', type=float, help='fixed scale: onsets per bar that read as 1 (with --s-ref)')
    ap.add_argument('--margin', type=float, help=f"target gap that counts for the ordering check (default {DEFAULTS['margin']:g})")
    a = ap.parse_args()
    over = {k: v for k, v in dict(s_ref=a.s_ref, a_ref=a.a_ref, margin=a.margin).items() if v is not None}
    try:
        rep = run(a.script, a.midi, over)
    except ValueError as e:
        sys.exit(f'Audit: {e}')
    print(text(rep))
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1))
    if a.csv:
        Path(a.csv).write_text(bars_csv(rep))
