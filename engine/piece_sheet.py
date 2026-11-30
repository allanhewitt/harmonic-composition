"""A one-page sheet for reading a piece script: sections, chords, and the sound and activity curves.

The sheet is the readable side of a piece script. The script is what the generator reads; the sheet shows the same
information so it can be checked by eye: the form, the chord under every bar, the written (or chosen) curves, and the
density levels the plan takes from them (levels 1 to 5, as for the default pads).

Run:  python3 piece_sheet.py ../pieces/examples/td_d_dorian_slow_evolution.yaml [out.html]
"""
import html
import sys

import harmonic_engine as H
import orchestration as O
import piece as P

W, LEFT, RIGHT = 1500, 120, 24
PLOT = W - LEFT - RIGHT

# muted section colours by name, then a rotation for any other name
TINTS = {'intro': '#8aa4c8', 'verse': '#8fbf9f', 'chorus': '#e0a96d', 'bridge': '#b89ad0', 'outro': '#9aa5b1'}
SPARE = ['#c7b36b', '#d98f8f', '#7fbcc4', '#b0b0b0']


def esc(x):
    return html.escape(str(x), quote=True)


def _tint(name, seen):
    key = name.lower()
    if key in TINTS:
        return TINTS[key]
    if key not in seen:
        seen[key] = SPARE[len(seen) % len(SPARE)]
    return seen[key]


def data_from(cfg, ctx, result):
    """The facts the sheet draws, from a script and the context and harmony result built from it."""
    g = ctx['global_parameters']
    bt = H.bar_ticks(g['meter'])
    runs = [dict(start=r['start_tick'] / bt, bars=r['duration_ticks'] / bt, symbol=r['chord_symbol'], roman=r.get('roman', ''))
            for r in H.chord_runs(result['events'])]
    curve = (ctx.get('curve') or {}).get('plan')
    plan = None
    orch = P.orchestration_settings(cfg, ctx)
    if curve and orch.get('contour') in ('curve', 'curve_split'):
        plan = O.plan_levels(ctx, 5, dict(O.DEFAULTS, **orch))
    return dict(song=g, sections=ctx['sections'], chords=runs, curves=curve, plan=plan, contour=orch.get('contour'),
                title=cfg['piece'].get('title') or 'Piece')


def build_sheet_data(cfg):
    """The facts the sheet draws, from a piece script (a dict as P.load gives)."""
    res = P.preview(cfg, 'harmony')
    return data_from(cfg, res['ctx'], res['result'])


def _x(bar, total):
    return LEFT + PLOT * bar / total


def render(data):
    g, secs, total = data['song'], data['sections'], data['song']['length']
    bpb = int(str(g['meter']).split('/')[0])
    seconds = total * bpb * 60 / g['tempo']
    seen, out = {}, []
    y = 0

    def add(s):
        out.append(s)

    # ---- header
    heading = f"{esc(data['title'])}"
    sub = f"{esc(g['key'])} · {g['tempo']} bpm · {esc(g['meter'])} · {total} bars · {int(seconds // 60)}:{int(seconds % 60):02d}"
    form = ' · '.join(f"{esc(s['identity'])} {s['bars']}" for s in secs)

    # ---- section bands
    y = 30
    add(f'<text x="8" y="{y - 8}" class="lab">Bar</text>')
    step = 8 if total <= 160 else 16
    for b in range(0, total + 1, step):
        add(f'<line x1="{_x(b, total):.1f}" y1="{y - 6}" x2="{_x(b, total):.1f}" y2="{y}" class="tick"/>')
        add(f'<text x="{_x(b, total):.1f}" y="{y - 10}" class="num" text-anchor="middle">{b + 1 if b < total else total}</text>')
    y += 4
    add(f'<text x="8" y="{y + 20}" class="lab">Sections</text>')
    for s in secs:
        x0, x1 = _x(s['start'], total), _x(s['start'] + s['bars'], total)
        add(f'<rect x="{x0 + 1:.1f}" y="{y}" width="{x1 - x0 - 2:.1f}" height="30" rx="4" fill="{_tint(s["identity"], seen)}"/>')
        label = f"{s['identity']} {s['occurrence']}" if s['occurrence'] > 1 or sum(1 for t in secs if t['identity'] == s['identity']) > 1 else s['identity']
        add(f'<text x="{(x0 + x1) / 2:.1f}" y="{y + 19}" class="sec" text-anchor="middle">{esc(label)} · {s["bars"]}</text>')
    y += 44

    # ---- chords
    add(f'<text x="8" y="{y + 20}" class="lab">Chords</text>')
    for c in data['chords']:
        x0, x1 = _x(c['start'], total), _x(c['start'] + c['bars'], total)
        add(f'<rect x="{x0 + 1:.1f}" y="{y}" width="{x1 - x0 - 2:.1f}" height="34" rx="3" class="chord"/>')
        wide = x1 - x0 > 46
        if wide:
            add(f'<text x="{(x0 + x1) / 2:.1f}" y="{y + 15}" class="sym" text-anchor="middle">{esc(c["symbol"])}</text>')
            add(f'<text x="{(x0 + x1) / 2:.1f}" y="{y + 28}" class="rom" text-anchor="middle">{esc(c["roman"])}</text>')
        else:
            add(f'<text x="{(x0 + x1) / 2:.1f}" y="{y + 21}" class="sym small" text-anchor="middle">{esc(c["symbol"])}</text>')
    y += 52

    # ---- curves
    cur = data['curves']
    if cur:
        top, h = y, 150
        add(f'<text x="8" y="{top + 14}" class="lab">Sound</text><text x="8" y="{top + 30}" class="lab key-s">solid</text>')
        add(f'<text x="8" y="{top + 54}" class="lab">Activity</text><text x="8" y="{top + 70}" class="lab key-a">dashed</text>')
        for v in (0, 0.5, 1):
            yy = top + h - v * h
            add(f'<line x1="{LEFT}" y1="{yy:.1f}" x2="{LEFT + PLOT}" y2="{yy:.1f}" class="grid"/>')
            add(f'<text x="{LEFT - 6}" y="{yy + 4:.1f}" class="num" text-anchor="end">{v:g}</text>')
        for s in secs[1:]:
            add(f'<line x1="{_x(s["start"], total):.1f}" y1="{top}" x2="{_x(s["start"], total):.1f}" y2="{top + h}" class="split"/>')

        def path(vals):
            pts = []
            for i, v in enumerate(vals):
                pts.append((_x(i, total), top + h - v * h))
                pts.append((_x(i + 1, total), top + h - v * h))
            return 'M' + ' L'.join(f'{px:.1f},{py:.1f}' for px, py in pts)
        en = cur['curves']['energy']
        area = path(en) + f' L{LEFT + PLOT:.1f},{top + h} L{LEFT},{top + h} Z'
        add(f'<path d="{area}" class="energy"/>')
        add(f'<path d="{path(cur["curves"]["sound"])}" class="line sound"/>')
        add(f'<path d="{path(cur["curves"]["activity"])}" class="line activity"/>')
        add(f'<text x="{LEFT + PLOT - 4}" y="{top + 14}" class="num" text-anchor="end">shaded: energy, the mean of the two</text>')
        y = top + h + 18

        # ---- density plan
        if data['plan']:
            split = data['contour'] == 'curve_split'
            rows = [('Sound level', 'sound_level', 'pads, lines in')] + \
                   ([('Activity level', 'activity_level', 'bass, seq, drums')] if split else [])
            for name, key, what in rows:
                add(f'<text x="8" y="{y + 16}" class="lab">{name}</text><text x="8" y="{y + 30}" class="lab small">{what}</text>')
                plan = data['plan']
                for k, p in enumerate(plan):
                    end = plan[k + 1]['bar'] if k + 1 < len(plan) else total
                    x0, x1 = _x(p['bar'], total), _x(end, total)
                    lvl = p.get(key) or p['level']
                    for n in range(5):
                        on = n < lvl
                        add(f'<rect x="{x0 + 1:.1f}" y="{y + 38 - (n + 1) * 7.4:.1f}" width="{x1 - x0 - 2:.1f}" height="6" '
                            f'class="{"on" if on else "off"} {"s" if key == "sound_level" else "a"}"/>')
                y += 52
            add(f'<text x="{LEFT}" y="{y + 4}" class="note">Levels run 1 to 5 and move one step a phrase towards the curve, so a sharp drop takes a few phrases to show.</text>')
            y += 18

    height = y + 16
    style = """
    .lab{font:12px system-ui,sans-serif;fill:var(--mut)} .lab.small{font-size:10px} .num{font:10px system-ui,sans-serif;fill:var(--mut)}
    .sec{font:600 12px system-ui,sans-serif;fill:#1a1a1a} .sym{font:600 13px system-ui,sans-serif;fill:var(--fg)} .sym.small{font-size:11px}
    .rom{font:11px system-ui,sans-serif;fill:var(--mut)} .note{font:11px system-ui,sans-serif;fill:var(--mut)}
    .chord{fill:var(--card);stroke:var(--line)} .tick,.grid{stroke:var(--line)} .split{stroke:var(--line);stroke-dasharray:2 3}
    .line{fill:none;stroke-width:2.4} .sound{stroke:#2f6fb0} .activity{stroke:#c0602b;stroke-dasharray:6 4}
    .energy{fill:var(--wash)} .key-s{fill:#2f6fb0} .key-a{fill:#c0602b}
    .on.s{fill:#2f6fb0} .on.a{fill:#c0602b} .off{fill:var(--off)}
    """
    return f"""<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(data['title'])}: piece sheet</title>
<style>
:root{{--fg:#1d1d1f;--mut:#5f6368;--line:#d0d3d8;--card:#fafafa;--wash:rgba(47,111,176,.10);--off:#ececec;--bg:#fff}}
@media (prefers-color-scheme:dark){{:root{{--fg:#eee;--mut:#a4a9b0;--line:#3e434a;--card:#25282c;--wash:rgba(120,170,225,.14);--off:#2c3035;--bg:#17191c}}}}
body{{margin:0;padding:20px;background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif}}
h1{{font-size:20px;margin:0 0 2px}} p{{margin:2px 0;color:var(--mut);font-size:13px}} .wrap{{overflow-x:auto}}
svg{{min-width:1100px;width:100%;height:auto;display:block;margin-top:14px}}{style}
</style></head><body>
<h1>{heading}</h1><p>{sub}</p><p>{form}</p>
<div class="wrap"><svg viewBox="0 0 {W} {height:.0f}" role="img" aria-label="Sections, chords and curves for {esc(data['title'])}">
{chr(10).join(out)}
</svg></div></body></html>"""


def sheet_for(cfg, ctx=None, result=None):
    """The sheet as one HTML page. Pass the context and result when they are already built."""
    if ctx is not None and result is not None:
        return render(data_from(cfg, ctx, result))
    return render(build_sheet_data(cfg))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    cfg = P.load(sys.argv[1])
    target = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1].rsplit('.', 1)[0] + '_sheet.html'
    with open(target, 'w', encoding='utf-8') as f:
        f.write(sheet_for(cfg))
    print(target)
