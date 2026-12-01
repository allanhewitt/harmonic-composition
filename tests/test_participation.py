"""Participation: parts rest while their curve is below their threshold."""
import copy
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import audit as AU
import harmonic_engine as H
import participation as PA
import piece as P

EX = os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples')
POP = os.path.join(EX, 'chart_pop_song.yaml')


def cfg_of(**part):
    cfg = P.merge(P.defaults(), P.load(POP))
    for k in ('m960', 'euclid', 'tb303', 'turing', 'poly', 'metro', 'marbles', 'rene', 'nodal', 'drift'):
        cfg['sequencers'][k]['enabled'] = k in ('m960', 'euclid')
    cfg['drums']['drummer']['enabled'] = True
    if part:
        cfg['participation'] = dict(enabled=True, **part)
    return cfg


def fake_parts():
    return [dict(id='m960', name='Seq 960', kind='seq'), dict(id='euclid', name='Seq Euclidean', kind='seq'),
            dict(id='drums_drummer', name='Drummer', kind='drums'), dict(id='pad2', name='Pad 2-note', kind='pad'),
            dict(id='bass', name='Bass 960', kind='bass')]


def full(cfg, **kw):
    return PA.check(dict(cfg, enabled=True, **kw))


@pytest.fixture(scope='module')
def built():
    cfg = cfg_of(mode='auto', start=0.2, end=0.7)
    return cfg, P.build(cfg)


# ---------------------------------------------------------------------------------------------------------
# settings
# ---------------------------------------------------------------------------------------------------------
class TestCheck:
    def test_defaults_are_off(self):
        s = PA.check({})
        assert s['enabled'] is False and s['mode'] == 'explicit' and s['parts'] == {}

    @pytest.mark.parametrize('bad,text', [
        (dict(mode='x'), 'mode'), (dict(curve='energy'), 'curve'), (dict(hysteresis=0.9), 'hysteresis'),
        (dict(start=1.5), 'start'), (dict(mode='auto', start=0.9, end=0.2), 'start'),
        (dict(parts={'seq': {}}), 'enter'), (dict(parts={'seq': {'enter': 0.3, 'x': 1}}), 'unknown'),
        (dict(parts={'seq': {'enter': 2}}), 'enter'), (dict(parts={'seq': {'enter': 0.3, 'exit': 0.5}}), 'exit'),
        (dict(parts={'seq': {'enter': 0.3, 'curve': 'z'}}), 'curve'),
    ])
    def test_errors(self, bad, text):
        with pytest.raises(ValueError, match=text):
            PA.check(bad)


# ---------------------------------------------------------------------------------------------------------
# rules
# ---------------------------------------------------------------------------------------------------------
class TestRules:
    def test_id_beats_name_beats_kind(self):
        cfg = full(PA.DEFAULTS, parts={'seq': {'enter': 0.2}, 'Seq 960': {'enter': 0.4}, 'euclid': {'enter': 0.6}})
        r = PA.rules_for(fake_parts(), cfg, 'pad2')
        assert r['m960']['enter'] == 0.4 and r['euclid']['enter'] == 0.6
        assert 'bass' not in r and 'drums_drummer' not in r

    def test_default_exit_uses_hysteresis(self):
        cfg = full(PA.DEFAULTS, hysteresis=0.1, parts={'m960': {'enter': 0.5}, 'euclid': {'enter': 0.5, 'exit': 0.2}})
        r = PA.rules_for(fake_parts(), cfg, 'pad2')
        assert r['m960']['exit'] == 0.4 and r['euclid']['exit'] == 0.2

    def test_a_rule_can_name_its_own_curve(self):
        cfg = full(PA.DEFAULTS, parts={'m960': {'enter': 0.5, 'curve': 'sound'}})
        assert PA.rules_for(fake_parts(), cfg, 'pad2')['m960']['curve'] == 'sound'

    def test_unknown_part_names_what_exists(self):
        cfg = full(PA.DEFAULTS, parts={'theremin': {'enter': 0.5}})
        with pytest.raises(ValueError, match='theremin.*m960'):
            PA.rules_for(fake_parts(), cfg, 'pad2')

    def test_constant_pad_never_rests(self):
        with pytest.raises(ValueError, match='constant pad'):
            PA.rules_for(fake_parts(), full(PA.DEFAULTS, parts={'pad2': {'enter': 0.5}}), 'pad2')
        # naming the whole kind leaves it out quietly
        r = PA.rules_for(fake_parts(), full(PA.DEFAULTS, parts={'pad': {'enter': 0.5}}), 'pad2')
        assert 'pad2' not in r

    def test_auto_spreads_sequencers_then_drums(self):
        r = PA.rules_for(fake_parts(), full(PA.DEFAULTS, mode='auto', start=0.2, end=0.8, hysteresis=0.05), 'pad2')
        assert [round(r[k]['enter'], 2) for k in ('m960', 'euclid', 'drums_drummer')] == [0.2, 0.5, 0.8]
        assert r['euclid']['exit'] == 0.45 and set(r) == {'m960', 'euclid', 'drums_drummer'}

    def test_auto_order_and_single_part(self):
        r = PA.rules_for(fake_parts(), full(PA.DEFAULTS, mode='auto', order=['drums', 'euclid'], start=0.1, end=0.9), 'pad2')
        assert r['drums_drummer']['enter'] == 0.1 and r['euclid']['enter'] == 0.9
        one = PA.rules_for(fake_parts(), full(PA.DEFAULTS, mode='auto', order=['m960'], start=0.3), 'pad2')
        assert one['m960']['enter'] == 0.3


class TestPresence:
    RULE = dict(enter=0.5, exit=0.4)

    def test_enters_at_the_threshold_and_leaves_below_exit(self):
        series = [0.2] * 2 + [0.5] * 2 + [0.45] * 2 + [0.3] * 2
        assert PA.presence(series, [0, 2, 4, 6], 8, self.RULE) == [False, True, True, False]

    def test_hysteresis_holds_a_part_in_but_does_not_let_it_in(self):
        series = [0.45] * 2 + [0.55] * 2 + [0.45] * 2
        assert PA.presence(series, [0, 2, 4], 6, self.RULE) == [False, True, True]
        assert PA.presence([0.45] * 6, [0, 2, 4], 6, self.RULE) == [False, False, False]


# ---------------------------------------------------------------------------------------------------------
# applying it to a piece
# ---------------------------------------------------------------------------------------------------------
class TestApply:
    def test_off_by_default_changes_nothing(self):
        _, _, doc, _ = P.build(cfg_of())
        assert 'participation' not in doc

    def test_off_with_rules_present_changes_nothing(self):
        cfg = cfg_of(mode='auto')
        cfg['participation']['enabled'] = False
        base = P.build(cfg_of())[2]
        doc = P.build(cfg)[2]
        assert 'participation' not in doc
        assert [len(p['notes']) for p in doc['parts']] == [len(p['notes']) for p in base['parts']]

    def test_parts_rest_and_others_are_untouched(self, built):
        cfg, (ctx, result, doc, plan) = built
        base = P.build(cfg_of())[2]
        rec = doc['participation']
        assert set(rec['rules']) == {'m960', 'euclid', 'drums_drummer'}
        for p, q in zip(base['parts'], doc['parts']):
            if p['id'] in rec['rules']:
                assert len(q['notes']) < len(p['notes'])
            else:
                assert q['notes'] == p['notes']
        assert any(not f for f in rec['presence']['m960']) and any(rec['presence']['m960'])

    def test_no_note_starts_in_an_out_phrase_and_none_runs_into_one(self, built):
        cfg, (ctx, result, doc, plan) = built
        bt = H.bar_ticks(doc['meter'])
        bounds = doc['participation']['phrases']
        ends = [b * bt for b in bounds[1:]] + [doc['end_tick']]
        for p in doc['parts']:
            flags = doc['participation']['presence'].get(p['id'])
            if flags is None:
                continue
            for n in p['notes']:
                k = max(i for i, b in enumerate(bounds) if b * bt <= n['start'])
                assert flags[k], (p['id'], n)
                if k + 1 < len(flags) and not flags[k + 1]:
                    assert n['start'] + n['duration'] <= ends[k]

    def test_stats_follow_the_notes_of_the_parts_that_rest(self, built):
        _, (_, _, doc, _) = built
        for p in doc['parts']:
            if p['id'] in doc['participation']['rules']:
                assert p['stats']['notes'] == len(p['notes'])

    def test_slide_indices_follow_the_notes_that_remain(self):
        doc = dict(meter='4/4', end_tick=4 * 1920, parts=[dict(
            id='m960', name='Seq 960', kind='seq', slides=[0, 2, 3], stats=dict(notes=4),
            notes=[dict(start=0, duration=100, pitch=60), dict(start=1920, duration=100, pitch=62),
                   dict(start=3840, duration=100, pitch=64), dict(start=5760, duration=100, pitch=65)])])
        result = dict(sections=[])
        curves = dict(sound=[0.9, 0.0, 0.9, 0.9], activity=[0.9, 0.0, 0.9, 0.9])
        old = PA.O.boundaries
        PA.O.boundaries = lambda r: [dict(bar=b) for b in range(4)]
        try:
            out = PA.apply(doc, result, dict(enabled=True, parts={'m960': {'enter': 0.5}}), curves)
        finally:
            PA.O.boundaries = old
        part = out['parts'][0]
        assert [n['pitch'] for n in part['notes']] == [60, 64, 65]
        assert part['slides'] == [0, 1, 2] and part['stats']['notes'] == 3
        assert doc['parts'][0]['slides'] == [0, 2, 3]

    def test_the_original_document_is_not_changed(self, built):
        cfg, (ctx, result, doc, plan) = built
        base = P.build(cfg_of())
        before = copy.deepcopy(base[2])
        PA.apply(base[2], base[1], cfg['participation'], base[0]['curve']['plan']['curves'])
        assert base[2] == before

    def test_a_script_without_a_curve_says_so(self):
        _, _, doc, _ = P.build(cfg_of())
        with pytest.raises(ValueError, match='curve'):
            PA.apply(doc, None, dict(enabled=True, mode='auto'), None)

    def test_a_higher_threshold_means_fewer_bars(self):
        lo = P.build(cfg_of(mode='explicit', parts={'m960': {'enter': 0.2}}))[2]['participation']['presence']['m960']
        hi = P.build(cfg_of(mode='explicit', parts={'m960': {'enter': 0.7}}))[2]['participation']['presence']['m960']
        assert sum(hi) < sum(lo)

    def test_override_curves_drive_the_rules(self):
        cfg = cfg_of(mode='explicit', parts={'m960': {'enter': 0.5}})
        n = 80
        flat = lambda v: dict(sound=[v] * n, activity=[v] * n, energy=[v] * n, balance=[0] * n)
        assert not any(P.build(cfg, curves=flat(0.0))[2]['participation']['presence']['m960'])
        assert all(P.build(cfg, curves=flat(1.0))[2]['participation']['presence']['m960'])


# ---------------------------------------------------------------------------------------------------------
# the audit sees it
# ---------------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def report(tmp_path_factory):
    d = tmp_path_factory.mktemp('part_audit')
    cfg = cfg_of(mode='auto', start=0.25, end=0.75)
    P.render(cfg, d, 'x', score=False, midi=True, live=False)
    rep = AU.audit(cfg, AU.load(d / 'x_midi'))
    return rep, AU.text(rep)


class TestAudit:

    def test_presence_table(self, report):
        rep, text = report
        names = {p['name']: p for p in rep['presence']}
        assert names['Seq 960']['silent_bars'] > 0 and names['Seq 960']['sections'][0] == 0.0
        assert all(0.0 <= x <= 1.0 for p in rep['presence'] for x in p['sections'])
        assert all(len(p['sections']) == len(rep['sections']) for p in rep['presence'])
        assert 'Presence' in text and 'silent bars' in text

    def test_the_constant_pad_is_never_silent(self, report):
        rep, _ = report
        assert next(p for p in rep['presence'] if p['name'].startswith('Pad 2'))['silent_bars'] == 0

    def test_reference_builds_include_participation(self, report):
        # the floor of the scale is the piece with its parts resting, so measured activity stays inside the scale
        rep, _ = report
        assert rep['scale']['a_lo'] < rep['scale']['a_hi']
        assert all(-0.35 <= s['activity']['residual'] <= 0.35 for s in rep['sections'])
