"""Explicit curves: sound and activity levels written section by section."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import curves as CV
import piece as P

FORM = 'intro 8\nverse 8\nchorus 8\nverse 8\noutro 8'
LEVELS = """
[intro]   sound 0.2 -> 0.4  activity 0.1
[verse]   sound 0.5         activity 0.3 -> 0.5
[verse 2] sound 0.6         activity 0.6
[chorus]  sound 0.9         activity 0.8
[outro]   sound 0.3 -> 0.0
"""


def propose(levels=LEVELS, glide=2, form=FORM, length=40):
    return CV.propose(song=dict(seed=3, length=length), structure=dict(model='explicit', explicit=form),
                      curve='explicit', levels=levels, glide=glide)


def test_parse_levels_reads_names_numbers_and_ramps():
    rows = CV.parse_levels(LEVELS)
    assert [(r['identity'], r['occurrence']) for r in rows] == [('intro', None), ('verse', None), ('verse', 2), ('chorus', None), ('outro', None)]
    assert rows[0]['sound'] == [0.2, 0.4] and rows[0]['activity'] == [0.1, 0.1]
    assert rows[1]['activity'] == [0.3, 0.5]


def test_one_curve_left_out_follows_the_other():
    rows = CV.parse_levels('[outro] sound 0.3 -> 0.0')
    assert rows[0]['activity'] == rows[0]['sound'] == [0.3, 0.0]


def test_comments_and_blank_lines_are_ignored():
    rows = CV.parse_levels('# a note\n\n[intro] sound 0.2 activity 0.1   # emerges\n')
    assert len(rows) == 1


@pytest.mark.parametrize('text, message', [
    ('', 'needs levels'),
    ('intro sound 0.2', 'section heading'),
    ('[intro] sound 1.4', '0 to 1'),
    ('[intro] sound high', 'needs sound and/or activity'),
    ('[intro]', 'needs sound and/or activity'),
    ('[intro] sound 0.2 loudness 0.4', 'could not read'),
    ('[intro] sound 0.2\n[intro] sound 0.3', 'appears twice'),
    ('[intro now] sound 0.2', 'look like'),
])
def test_bad_levels_give_a_plain_message(text, message):
    with pytest.raises(ValueError, match=message):
        CV.parse_levels(text)


def test_ramps_run_across_the_section_and_glide_joins_sections():
    r = propose(glide=0)
    s = r['plan']['curves']['sound']
    assert s[0] == pytest.approx(0.2) and s[7] == pytest.approx(0.4)        # intro ramp
    assert s[8] == pytest.approx(0.5)                                      # no glide: a step into the verse
    r = propose(glide=2)
    s = r['plan']['curves']['sound']
    assert 0.4 < s[8] < s[9] < 0.5 + 1e-9                                   # moves in from the intro's end level
    assert s[10] == pytest.approx(0.5)


def test_numbered_heading_beats_the_plain_one():
    s = propose(glide=0)['plan']['sections']
    assert s[1]['sound'] == pytest.approx(0.5) and s[3]['sound'] == pytest.approx(0.6)


def test_missing_section_is_named():
    with pytest.raises(ValueError, match=r'no line for chorus 1'):
        propose(levels='[intro] sound 0.2\n[verse] sound 0.5\n[outro] sound 0.3')


def test_energy_balance_order_and_similarity_follow():
    c = propose()['plan']['curves']
    assert set(c) >= {'sound', 'activity', 'energy', 'balance', 'order', 'similarity'}
    assert c['energy'][20] == pytest.approx((c['sound'][20] + c['activity'][20]) / 2, abs=0.002)
    assert len(c['sound']) == 40


def test_explicit_without_levels_is_refused():
    with pytest.raises(ValueError, match='needs levels'):
        CV.choose('explicit', 'explicit', 1)


def test_negative_glide_is_refused():
    with pytest.raises(ValueError, match='glide'):
        CV.choose('explicit', 'explicit', 1, levels=LEVELS, glide=-1)


def test_density_plan_follows_the_written_levels():
    base = P.load(os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples', 'chart_pop_song.yaml'))
    base['curve'] = dict(base['curve'], curve='explicit', levels="""
[intro]  sound 0.1 activity 0.1
[verse]  sound 0.5 activity 0.5
[chorus] sound 0.95 activity 0.95
[bridge] sound 0.1 activity 0.1
[outro]  sound 0.1 activity 0.1
""", glide=0)
    base['orchestration'] = dict(base.get('orchestration') or {}, contour='curve_split', randomness=0)
    res = P.preview(base, 'structure')
    plan, sections = res['plan'], res['ctx']['sections']
    targets, levels = {}, {}
    for ph in plan:
        name = sections[ph['section']]['identity']
        targets.setdefault(name, []).append(ph['sound_target'])
        levels.setdefault(name, []).append(ph['sound_level'])
    # the targets are the written curve, phrase by phrase
    assert min(targets['chorus']) > max(targets['bridge'])
    assert min(targets['chorus']) > max(targets['intro'])
    # the levels move towards them (one step a phrase), so the bridge opens below the chorus before it
    assert levels['bridge'][0] < levels['chorus'][-1]
    assert levels['outro'][-1] <= levels['outro'][0]


def test_resolved_script_keeps_the_levels():
    import yaml
    base = P.load(os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples', 'td_d_dorian_slow_evolution.yaml'))
    res = P.preview(base, 'harmony')
    again = yaml.safe_load(yaml.safe_dump(P.resolve(base, res['ctx'], res['result'])))
    assert again['curve']['curve'] == 'explicit' and '[bridge]' in again['curve']['levels']
    assert again['curve']['chosen']['mode'] == 'explicit'
    rebuilt = P.preview(again, 'structure')['ctx']['curve']['plan']['curves']['sound']
    assert rebuilt == res['ctx']['curve']['plan']['curves']['sound']
