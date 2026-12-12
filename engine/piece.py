"""Run a piece script: one YAML file describes the whole piece, from song parameters to parts.

    python3 piece.py my_piece.yaml            # score (PDF, if LilyPond is installed) and MIDI
    python3 piece.py my_piece.yaml --no-score
    python3 piece.py my_piece.yaml --all      # build, draw the one-page sheet (<stem>_sheet.html), zip the MIDI
                                              # (Arrange) and write the Live Session clips (<stem>_live.zip)
                                              # (--sheet, --zip and --live do one each)

Anything left out of the script takes its default. Next to the outputs the runner writes
<stem>_resolved.yaml: the script with every default filled in, so a result can always be rebuilt exactly.

Sections of the script (all optional except piece):
  piece          title, key, tempo, meter, length, seed            (step 1)
  stages         structure_variant, harmony_variant: which alternative of the structure and of the harmony to take
                 (0 is the first; the staged app raises them for New variant, and the resolved script keeps them)
  structure      form model and its settings                       (step 2)
  curve          overall curves (sound, activity, energy, order, similarity): curve (none by default, auto,
                 random or a library entry), lead_in (auto, off, on, bars or overrides), balance (none or a preset)
  harmony        harmonic engine settings                          (step 3)
  pads           pad2 / pad3 settings                              (step 4)
  orchestration  constant pad, density contour, randomness, seed   (shared density plan)
  bass           Moog 960 bass settings; enabled: false to leave it out
  lines          tenor / alto / descant settings and seed; enabled: false to leave them out
  sequencers     one entry per sequencer engine (m960, ...), each on by default; enabled: false to leave it out
  density        keep (0-100), mode (even/flatten/contrast), per-part keep, randomness, seed
  participation  enabled, mode, curve, parts, order, start, end: parts enter and leave as a curve crosses a threshold
  live           enabled, boundary, per_part, ... (Ableton Live Session clips, one per part per section)
  output         folder, stem, score, midi, program_change, expression, anchor (events in the Arrange files)
"""
import copy, json, sys
from pathlib import Path
import yaml
import composition_generator as C
import harmonic_engine as H
import parts as PT
import orchestration as O
import bass960 as B
import lines as LN
import thinning as T
import sequencers as SQ
import counterpoint as CP
import drums as DR
import notation as N
import midi_export as MX
import live_export as LV
import participation as PA

VERSION = '0.0.1'
SECTIONS = ('piece', 'stages', 'structure', 'curve', 'harmony', 'pads', 'orchestration', 'bass', 'lines', 'sequencers', 'rhythm', 'drums', 'density',
            'participation', 'live', 'output')


def defaults():
    return dict(
        piece=dict(title='Untitled piece', key='C major', tempo=100, meter='4/4', length=64, seed=42),
        structure=copy.deepcopy(C.STRUCTURE_DEFAULTS),
        stages=dict(structure_variant=0, harmony_variant=0),
        curve=dict(curve='none', lead_in='auto', balance='none', levels='', glide=2),
        harmony={},
        pads=PT.default_settings(),
        orchestration=copy.deepcopy(O.DEFAULTS),
        bass=dict(copy.deepcopy(B.DEFAULTS), enabled=True),
        lines=dict({k: {kk: vv for kk, vv in v.items() if kk != 'ladder'} for k, v in LN.LINES.items()}, seed=1, enabled=True),
        sequencers=SQ.defaults(),
        rhythm=CP.defaults(),
        drums=DR.defaults(),
        density=copy.deepcopy(T.DEFAULTS),
        participation=copy.deepcopy(PA.DEFAULTS),
        live=copy.deepcopy(LV.DEFAULTS),
        output=dict(folder='piece_output', stem=None, score=True, midi=True, program_change=False, expression=False, anchor=True))


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path):
    return parse(Path(path).read_text())


def song_settings(cfg):
    pc = cfg['piece']
    return dict(composition=str(pc['title']), key=str(pc['key']), tempo=str(pc['tempo']), meter=str(pc['meter']),
                length=str(pc['length']), seed=str(pc['seed']))


def stage_variants(cfg):
    st = cfg.get('stages') or {}
    return int(st.get('structure_variant', 0)), int(st.get('harmony_variant', 0))


def orchestration_settings(cfg, ctx, curves=None):
    """The density plan settings, with the overall curves added when the contour follows them.

    `curves` (per-bar lists under sound, activity and energy) replaces the script's curves for the density plan only,
    with the sound/activity split contour: the audit uses it to build reference versions of a piece."""
    orch = dict(cfg['orchestration'])
    if curves is not None:
        orch['contour'], orch['curves'] = 'curve_split', curves
    elif orch.get('contour') in ('curve', 'curve_split'):
        orch['curves'] = ((ctx.get('curve') or {}).get('plan') or {}).get('curves')
    return orch


def preview(cfg, stage):
    """Run the pipeline only as far as one stage, for looking at and accepting it before going on.

    stage 'structure' (also used for the curves): song parameters, curve and structure, plus the density plan
    the sections and curves imply (levels 1-5, as for the default pads). stage 'harmony': the chord chart. Nothing
    is written to disk. The result is a function of the script (including its stage variants), so what is accepted
    is exactly what the full run builds."""
    song = song_settings(cfg)
    sv, hv = stage_variants(cfg)
    if stage in ('curves', 'structure'):
        ctx = C.compose_structure(song, cfg['structure'], structure_variant=sv, curve=cfg.get('curve'))
        plan = O.plan_levels(ctx, 5, dict(O.DEFAULTS, **orchestration_settings(cfg, ctx)))
        return dict(stage=stage, ctx=ctx, plan=plan)
    if stage == 'harmony':
        ctx, result = C.compose(song, cfg['structure'], cfg['harmony'], structure_variant=sv, harmony_variant=hv,
                                curve=cfg.get('curve'))
        return dict(stage=stage, ctx=ctx, result=result)
    raise ValueError("Preview stage must be 'structure' or 'harmony'.")


def build(cfg, curves=None):
    pc = cfg['piece']
    song = song_settings(cfg)
    sv, hv = stage_variants(cfg)
    ctx, result = C.compose(song, cfg['structure'], cfg['harmony'], structure_variant=sv, harmony_variant=hv,
                            curve=cfg.get('curve'))
    doc = PT.generate_parts(result, cfg['pads'])
    orch = orchestration_settings(cfg, ctx, curves)
    plan = None
    if len([p for p in doc['parts'] if p['kind'] == 'pad']) == 2:
        doc = O.arrange_pads(doc, result, orch)
        plan = doc['orchestration']['plan']
    else:
        top = 5
        plan = O.plan_levels(result, top, dict(O.DEFAULTS, **orch))
    extra = []
    if cfg['lines'].get('enabled', True):
        lset = {k: v for k, v in cfg['lines'].items() if k in LN.LINES}
        extra += LN.generate(doc, result, plan, dict(lset, seed=cfg['lines'].get('seed', 1)))
    if cfg['bass'].get('enabled', True):
        extra.append(B.generate(doc, result, plan, {k: v for k, v in cfg['bass'].items() if k != 'enabled'}))
    seqs = SQ.generate(doc, result, plan, cfg.get('sequencers') or {})
    voices = CP.generate(doc, result, plan, cfg.get('rhythm') or {})
    kit = DR.generate(doc, result, plan, cfg.get('drums') or {})
    lines_first = [p for p in extra if p['kind'] == 'line'][::-1]
    doc = dict(doc, parts=voices + seqs + lines_first + doc['parts'] + [p for p in extra if p['kind'] == 'bass'] + kit)
    doc = T.apply(doc, result, cfg['density'], constant=cfg['orchestration'].get('constant', 'pad2'))
    if (cfg.get('participation') or {}).get('enabled'):          # parts rest where their curve is below their threshold
        used = curves if curves is not None else ((ctx.get('curve') or {}).get('plan') or {}).get('curves')
        doc = PA.apply(doc, result, cfg['participation'], used, constant=cfg['orchestration'].get('constant', 'pad2'))
    return ctx, result, doc, plan


def groove_lab_composition(cfg, ctx, result):
    """Versioned interchange of resolved harmony and section architecture (not generated parts)."""
    g = ctx['global_parameters']
    bt = H.bar_ticks(g['meter'])
    sections = result['sections']
    names = [str(s['identity']) for s in sections]
    return dict(
        format='groove-lab-composition', version=1,
        title=str(cfg['piece'].get('title') or 'Piece'),
        key=str(g['key']), tempo=float(g['tempo']), meter=str(g['meter']),
        bars=sum(int(s['bars']) for s in sections), bar_ticks=int(bt),
        sections=[dict(name=name + (f" {s['occurrence']}" if names.count(name) > 1 else ''),
                       start_bar=int(s['start']) + 1, bars=int(s['bars']))
                  for s, name in zip(sections, names)],
        chords=[dict(start_tick=int(e['start_tick']), duration_ticks=int(e['duration_ticks']),
                     symbol=str(e['chord_symbol'])) for e in H.chord_runs(result['events'])],
    )


def render(cfg, folder, stem, score=True, midi=True, sheet=False, live=None):
    """Build the piece described by a merged script `cfg` and write its outputs into `folder`."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ctx, result, doc, plan = build(cfg)
    written = []
    pc = cfg['piece']
    sub = f"{pc['key']} · {pc['tempo']} BPM · {pc['meter']} · {doc['end_tick'] // H.bar_ticks(doc['meter'])} bars"
    if cfg['density']['keep'] < 100 or cfg['density']['parts']:
        sub += f" · density {cfg['density']['keep']}% ({cfg['density']['mode']})"
    if score:
        written += N.write_score(result, doc, folder, stem, title=str(pc['title']), subtitle=sub)
    if midi:
        oc = cfg['output']
        written += MX.write(result, doc, folder / f'{stem}_midi', stem, title=str(pc['title']), program=bool(oc.get('program_change', False)),
                            expression=bool(oc.get('expression', False)), anchor=bool(oc.get('anchor', True)))
    lv = LV.check(cfg.get('live'))
    if live is not None:                         # the caller can switch the Session export on or off for this run
        lv['enabled'] = bool(live)
    if lv['enabled']:                            # Ableton Live Session View: one clip per part per section
        live_dir = folder / f'{stem}_live'
        written += LV.write(result, doc, live_dir, stem, lv, title=str(pc['title']))
        written.append(LV.bundle(live_dir, folder / f'{stem}_live.zip'))
    resolved = folder / f'{stem}_resolved.yaml'
    resolved.write_text(dump(resolve(cfg, ctx, result), header=provenance(result)))
    written.append(resolved)
    groove = folder / f'{stem}_groove_lab.json'
    groove.write_text(json.dumps(groove_lab_composition(cfg, ctx, result), indent=2) + '\n', encoding='utf-8')
    written.append(groove)
    if sheet:                                    # the one-page sheet for reading the piece: sections, chords, curves
        import piece_sheet
        page = folder / f'{stem}_sheet.html'
        page.write_text(piece_sheet.sheet_for(cfg, ctx, result), encoding='utf-8')
        written.append(page)
    return dict(context=ctx, result=result, doc=doc, plan=plan, files=written)


def resolve(cfg, ctx, result):
    """The script as actually used: drawn values (an automatic seed, key, tempo or length range) replaced by the
    values chosen, and the harmony section filled with every effective setting, so reloading it rebuilds the same
    piece even if defaults change later."""
    out = copy.deepcopy(cfg)
    g = (ctx or {}).get('global_parameters', {})
    for k in ('key', 'tempo', 'meter', 'length', 'seed'):
        if k in g:
            out['piece'][k] = g[k]
    chosen = (ctx or {}).get('curve')
    if chosen:                                   # what the curve setting came to (reloading the setting gives the same)
        ch = chosen['choice']
        out['curve'] = dict(out.get('curve') or {}, chosen=dict(
            mode=ch['mode'], entries=ch['entries'], chain=ch['chain'], shape_led=ch['shape_led'],
            lead_in=ch['lead_in'], balance=ch['balance']))
    out['harmony'] = {k: v for k, v in result['settings'].items() if k not in ('key', 'tempo', 'meter', 'seed')}
    return out


def provenance(result):
    import counterpoint as CP_, seqcore as SC_, drums as DR_
    return (f"Resolved script: every setting used for this result. Reloading it rebuilds the same piece with these "
            f"versions: piece runner {VERSION}, generator {C.VERSION}, harmonic engine {result.get('engine')}, "
            f"parts {PT.VERSION}, sequencers {SC_.VERSION}, rhythm family {CP_.VERSION}, drums {DR_.VERSION}, density filter {T.VERSION}.")


def dump(cfg, header=None):
    text = yaml.safe_dump(json.loads(json.dumps(cfg)), sort_keys=False, allow_unicode=True)
    return (f'# {header}\n' if header else '') + text


def parse(text):
    """Merge a script given as YAML text with the defaults (same checks as load)."""
    script = yaml.safe_load(text) or {}
    if not isinstance(script, dict):
        raise ValueError('A piece script is a set of sections such as piece:, harmony:, bass:.')
    unknown = set(script) - set(SECTIONS)
    if unknown:
        raise ValueError(f"Unknown script sections: {', '.join(sorted(unknown))}. Allowed: {', '.join(SECTIONS)}.")
    if 'piece' not in script:
        raise ValueError('The script needs a piece: section (title, key, tempo, meter, length, seed).')
    return merge(defaults(), script)


def run(path, score=None, midi=None, sheet=False, zip_midi=False, live=None):
    cfg = load(path)
    out = cfg['output']
    stem = out['stem'] or Path(path).stem
    r = render(cfg, out['folder'], stem, out['score'] if score is None else score,
               out['midi'] if midi is None else midi, sheet=sheet, live=live)
    if zip_midi:                                 # one zip of the MIDI files, ready to send or import
        import zipfile
        src = Path(out['folder']) / f'{stem}_midi'
        if src.is_dir():
            target = Path(out['folder']) / f'{stem}_midi.zip'
            with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
                for f in sorted(src.iterdir()):
                    z.write(f, f.name)
            r['files'].append(target)
    return r


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    everything = '--all' in sys.argv              # one command: build, draw the sheet, zip the MIDI
    r = run(args[0], score=False if '--no-score' in sys.argv else None,
            sheet=everything or '--sheet' in sys.argv, zip_midi=everything or '--zip' in sys.argv,
            live=True if everything or '--live' in sys.argv else None)
    print(H.chart_text(r['result']))
    for p in r['doc']['parts']:
        kept = r['doc']['thinning']['report'].get(p['id'], {}).get('kept')
        print(f"{p['name']:<28} {len(p['notes']):>5} notes" + (f'  kept {kept:.0%}' if kept is not None else ''))
    print('\n'.join(str(f) for f in r['files']))
