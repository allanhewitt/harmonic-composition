"""The readable piece sheet."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import piece as P
import piece_sheet as S

EX = os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples')


def test_sheet_shows_sections_chords_and_curves():
    html = S.sheet_for(P.load(os.path.join(EX, 'td_d_dorian_slow_evolution.yaml')))
    for text in ('Slow evolution in D dorian', 'D dorian', '100 bpm', '144 bars', '5:45', 'bridge · 16', 'Bm7b5', 'Gadd9',
                 'Sound level', 'Activity level', 'class="line sound"', 'class="line activity"'):
        assert text in html, text


def test_sheet_without_a_curve_still_draws_form_and_chords():
    cfg = P.load(os.path.join(EX, 'chart_pop_song.yaml'))
    cfg['curve'] = dict(cfg['curve'], curve='none')
    cfg['orchestration'] = dict(cfg.get('orchestration') or {}, contour='role')
    html = S.sheet_for(cfg)
    assert 'chorus' in html and 'Bm' in html
    assert 'class="line sound"' not in html


def test_sheet_escapes_the_title():
    cfg = P.load(os.path.join(EX, 'chart_pop_song.yaml'))
    cfg['piece']['title'] = 'A <b>&</b> B'
    html = S.sheet_for(cfg)
    assert '<b>&</b>' not in html and 'A &lt;b&gt;&amp;&lt;/b&gt; B' in html
