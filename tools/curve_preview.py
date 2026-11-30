"""Pictures of the curve prototype (needs matplotlib, which the generator itself does not).

    python3 tools/curve_preview.py forms   out.png [--curve auto] [--length 96] [--seed 7]
    python3 tools/curve_preview.py library out.png

forms    one panel for each form model: the proposed structure (shaded sections) and its curves
library  one panel for each library entry at its default settings
"""
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import curves as CV
import gcl_structure as G

COL = dict(sound='#0072B2', activity='#E69F00', order='#009E73', similarity='#CC79A7', energy='#222222')
STYLE = dict(sound='-', activity='-', order='--', similarity=':', energy='-')
WIDTH = dict(sound=1.8, activity=1.8, order=1.6, similarity=1.6, energy=0.9)


def draw(ax, curves, rows=None, title=''):
    n = len(curves['sound'])
    x = range(1, n + 1)
    if rows:
        for i, s in enumerate(rows):
            if i % 2:
                ax.axvspan(s['start'] + 0.5, s['start'] + s['bars'] + 0.5, color='#000000', alpha=0.06, lw=0)
            ax.text(s['start'] + s['bars'] / 2 + 0.5, 1.045, s['identity'].replace('_', ' '), ha='center', va='bottom', fontsize=7)
    for c in ('sound', 'activity', 'order', 'similarity', 'energy'):
        ax.plot(x, curves[c], STYLE[c], color=COL[c], lw=WIDTH[c], label=c)
    ax.set_ylim(0, 1)
    ax.set_xlim(0.5, n + 0.5)
    ax.set_title(title, fontsize=10, pad=24 if rows else 6, loc='left')
    ax.tick_params(labelsize=8)
    for sp in ('top', 'right'):
        ax.spines[sp].set_visible(False)


def forms(out, curve='auto', length='96', seed='7'):
    models = [m for m in G.MODELS if m != 'explicit']
    fig, axes = plt.subplots(3, 3, figsize=(16, 10.5))
    for ax, m in zip(axes.flat, models):
        r = CV.propose(dict(length=length, seed=seed), dict(model=m), curve)
        ch = r['curve']
        name = ' then '.join(c['entry'] for c in ch['chain']) if ch['chain'] else ch['entries']['sound']
        draw(ax, r['plan']['curves'], r['structure'], f"{m}  ->  {name}" + ('  (shape-led)' if ch['shape_led'] else ''))
        ax.set_xlabel('bar', fontsize=8)
    for ax in list(axes.flat)[len(models):]:
        ax.axis('off')
    h, l = axes.flat[0].get_legend_handles_labels()
    fig.legend(h, l, loc='lower center', ncol=5, frameon=False, fontsize=10)
    fig.suptitle(f'Curve prototype: proposed structure and curves for each form model (curve = {curve}, {length} bars, seed {seed})', fontsize=12, x=0.01, ha='left')
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    fig.savefig(out, dpi=110)


def library(out):
    ids = CV.CREATIVE
    fig, axes = plt.subplots(3, 4, figsize=(17, 10.5))
    for ax, e in zip(axes.flat, ids):
        c = CV.shape_bars(e, CV._params(e), 96)
        c['energy'] = [(a + b) / 2 for a, b in zip(c['sound'], c['activity'])]
        draw(ax, c, None, e + '\n' + textwrap.fill(CV.SHAPES[e]['text'], 52))
        ax.set_xlabel('bar', fontsize=8)
    for ax in list(axes.flat)[len(ids):]:
        ax.axis('off')
    h, l = axes.flat[0].get_legend_handles_labels()
    fig.legend(h, l, loc='lower center', ncol=5, frameon=False, fontsize=10)
    fig.suptitle('Curve library: shape entries at their default settings (96 bars)', fontsize=12, x=0.01, ha='left')
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    fig.savefig(out, dpi=105)


def balance(out, length='96', seed='7'):
    """verse_chorus at one energy curve with three balances."""
    fig, axes = plt.subplots(3, 1, figsize=(13, 11), sharex=True)
    for ax, b in zip(axes, (None, 'alternate', 'sustained_to_busy')):
        r = CV.propose(dict(length=int(length), seed=int(seed)), dict(model='verse_chorus'), 'auto', lead_in='auto', balance=b)
        draw(ax, r['plan']['curves'], r['structure'], f"balance: {b or 'none (the entry own split)'}")
    axes[-1].set_xlabel('bar', fontsize=8)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc='lower center', ncol=5, frameon=False, fontsize=10)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, dpi=105)


def leadin(out, length='96', seed='7'):
    """verse_chorus with and without lead-ins, one above the other."""
    fig, axes = plt.subplots(2, 1, figsize=(13, 8.5), sharex=True)
    for ax, mode, label in zip(axes, ('off', 'auto'), ('lead-in off (steps only)', 'lead-in auto (verse builds into chorus, bridge dips before the last chorus)')):
        r = CV.propose(dict(length=int(length), seed=int(seed)), dict(model='verse_chorus'), 'auto', lead_in=mode)
        draw(ax, r['plan']['curves'], r['structure'], label)
    axes[1].set_xlabel('bar', fontsize=8)
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc='lower center', ncol=5, frameon=False, fontsize=10)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out, dpi=105)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('forms', 'library', 'leadin', 'balance'):
        sys.exit(__doc__)
    opt = {a[i][2:]: a[i + 1] for i in range(2, len(a) - 1, 2) if a[i].startswith('--')}
    {'forms': lambda: forms(a[1], **opt), 'library': lambda: library(a[1]), 'leadin': lambda: leadin(a[1], **opt), 'balance': lambda: balance(a[1], **opt)}[a[0]]()
