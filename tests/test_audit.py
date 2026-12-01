"""MIDI audit: the MIDI reader, the per-bar measures, the comparison with the curves, and the reference builds."""
import copy
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import audit as AU
import midi_export as MX
import midi_read as MR
import piece as P

EX = os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples')
POP = os.path.join(EX, 'chart_pop_song.yaml')
NO_CURVE = os.path.join(EX, 'motorik_drive.yaml')
BT = 1920                                           # 4/4 at 480 ticks per quarter note


def cfg_of(path, **over):
    cfg = P.merge(P.defaults(), P.load(path))
    for k, v in over.items():
        cfg[k] = P.merge(cfg[k], v)
    return cfg


def midi_bytes(parts, end, meter=(4, 4)):
    """A type 1 file made the way the exporters make it: a conductor track and one track per part."""
    head = MX.encode([(0, 0, MX.meta_text(0x03, 't')), (0, 1, b'\xff\x51\x03' + (500000).to_bytes(3, 'big')),
                      (0, 1, b'\xff\x58\x04' + bytes([meter[0], {2: 1, 4: 2, 8: 3}[meter[1]], 24, 8])),
                      (0, 3, MX.meta_text(0x06, 'verse 1 | C major'))], end)
    tracks = [head] + [MX.part_track(p, end) for p in parts]
    return MX.midi_file(tracks)


def part(name, notes, channel=0, kind='pad'):
    return dict(name=name, channel=channel, kind=kind, program=1,
                notes=[dict(start=a, duration=d, pitch=p, velocity=80) for a, d, p in notes])


# ---------------------------------------------------------------------------------------------------------
# reader
# ---------------------------------------------------------------------------------------------------------
class TestReader:
    def test_reads_what_the_exporter_wrote(self):
        data = midi_bytes([part('Pad', [(0, 960, 60), (960, 960, 64)]), part('Drums', [(0, 120, 36)], channel=9, kind='drums')], 4 * BT)
        m = MR.read(data)
        assert m['ppq'] == 480 and m['meter'] == (4, 4) and m['end_tick'] == 4 * BT
        assert m['tempo_bpm'] == pytest.approx(120.0)
        assert m['markers'] == [(0, 'verse 1 | C major')]
        pad, drums = m['tracks'][1], m['tracks'][2]
        assert pad['name'] == 'Pad' and [n[:3] for n in pad['notes']] == [(0, 960, 60), (960, 1920, 64)]
        assert drums['channels'] == [9]

    def test_running_status_and_zero_velocity_note_off(self):
        # note on 60, then (running status) note on 64, then both off as velocity-zero note-ons
        body = bytes([0, 0x90, 60, 80, 0, 64, 80, 120, 60, 0, 0, 64, 0, 0, 0xFF, 0x2F, 0])
        data = b'MThd' + (6).to_bytes(4, 'big') + bytes([0, 0, 0, 1, 1, 0xE0]) + b'MTrk' + len(body).to_bytes(4, 'big') + body
        t = MR.read(data)['tracks'][0]
        assert [n[:3] for n in t['notes']] == [(0, 120, 60), (0, 120, 64)]

    def test_note_left_sounding_ends_with_the_track(self):
        body = bytes([0, 0x90, 60, 80, 0x83, 0x60, 0xFF, 0x2F, 0])         # off never comes; end of track at tick 480
        data = b'MThd' + (6).to_bytes(4, 'big') + bytes([0, 0, 0, 1, 1, 0xE0]) + b'MTrk' + len(body).to_bytes(4, 'big') + body
        t = MR.read(data)['tracks'][0]
        assert t['notes'] == [(0, 480, 60, 80, 0)]

    def test_rejects_other_files(self):
        with pytest.raises(ValueError):
            MR.read(b'RIFF....')


# ---------------------------------------------------------------------------------------------------------
# measures
# ---------------------------------------------------------------------------------------------------------
class TestMeasure:
    def load_synthetic(self, tmp_path, parts, end):
        f = tmp_path / 'p.mid'
        f.write_bytes(midi_bytes(parts, end))
        return AU.load(f)

    def test_sound_counts_sustained_notes_in_bar_lengths(self, tmp_path):
        # one note rings through bar 1 and half of bar 2; another is a quarter note in bar 2
        m = self.load_synthetic(tmp_path, [part('Pad', [(0, BT + BT // 2, 60), (BT, 480, 64)])], 2 * BT)
        r = AU.measure(m)
        p = r['parts'][0]
        assert r['bars'] == 2
        assert p['sound'] == pytest.approx([1.0, 0.5 + 0.25])
        assert p['onsets'] == [1, 1]

    def test_drums_count_as_activity_not_sound(self, tmp_path):
        m = self.load_synthetic(tmp_path, [part('Pad', [(0, BT, 60)]), part('Drummer', [(0, 240, 36), (480, 240, 38)], channel=9, kind='drums')], BT)
        r = AU.measure(m)
        assert [p['family'] for p in r['parts']] == ['pad', 'drums']
        tot = AU._totals(r, drums_in_sound=False, drums_in_activity=True)
        assert tot['S'] == pytest.approx(1.0) and tot['A'] == 3
        tot = AU._totals(r, drums_in_sound=True, drums_in_activity=False)
        assert tot['S'] > 1.0 and tot['A'] == 1

    def test_family_from_name_and_channel(self):
        assert AU.family_of('Pad 2-note') == 'pad'
        assert AU.family_of('Bass 960') == 'bass'
        assert AU.family_of('Seq René') == 'seq'
        assert AU.family_of('Descant (Diva)') == 'line'
        assert AU.family_of('Alto line (Poly-800)') == 'line'
        assert AU.family_of('Voice 2') == 'voice'
        assert AU.family_of('Anything', channels=[9]) == 'drums'
        assert AU.family_of('Mystery') == 'other'
        assert AU.family_of('Seq 960', kinds={'Seq 960': 'bass'}) == 'bass'           # the script's own kind wins

    def test_bar_ticks_follow_the_files_meter(self):
        assert AU.bar_ticks(dict(meter=(4, 4), ppq=480)) == 1920
        assert AU.bar_ticks(dict(meter=(6, 8), ppq=480)) == 1440
        with pytest.raises(ValueError):
            AU.bar_ticks(dict(meter=None, ppq=480))


# ---------------------------------------------------------------------------------------------------------
# statistics
# ---------------------------------------------------------------------------------------------------------
class TestStats:
    def test_correlations(self):
        assert AU._pearson([1, 2, 3, 4], [2, 4, 6, 8]) == pytest.approx(1.0)
        assert AU._pearson([1, 2, 3, 4], [8, 6, 4, 2]) == pytest.approx(-1.0)
        assert AU._pearson([1, 1, 1], [1, 2, 3]) is None                      # a constant series has no correlation
        assert AU._spearman([1, 2, 3, 4], [1, 4, 9, 100]) == pytest.approx(1.0)
        assert AU._spearman([1, 2, 2, 3], [1, 2, 2, 3]) == pytest.approx(1.0)  # ties share a rank

    def test_fit_and_errors(self):
        a, b = AU._fit([0, 1, 2], [1, 3, 5])
        assert (a, b) == (pytest.approx(1.0), pytest.approx(2.0))
        assert AU._fit([1, 1], [1, 2]) is None
        e = AU._errors([0.5, 0.7], [0.4, 0.9])
        assert e['bias'] == pytest.approx(-0.05) and e['mae'] == pytest.approx(0.15) and e['rmse'] == pytest.approx(0.1581, abs=1e-3)

    def test_ordering_finds_pairs_and_names_the_cause(self):
        def sec(name, t, plan, meas):
            return dict(name=name, sound=dict(target=t, plan=plan, measured=meas))
        secs = [sec('verse 1', 0.4, 0.4, 0.5), sec('chorus 1', 0.8, 0.8, 0.9), sec('outro 1', 0.2, 0.5, 0.6),
                sec('bridge 1', 0.55, 0.55, 0.4)]
        o = AU._ordering(secs, 'sound', 0.1)
        wrong = {(v['higher_target'], v['lower_target']): v['cause'] for v in o['violations']}
        assert wrong == {('verse 1', 'outro 1'): 'plan',          # the plan already had outro above verse
                         ('bridge 1', 'verse 1'): 'parts',        # the plan was right, the parts were not
                         ('bridge 1', 'outro 1'): 'parts'}
        assert o['pairs'] == 6 and o['wrong'] == 3 and o['agreement'] == 0.5
        # a pair closer than the margin is not counted
        assert AU._ordering([sec('a', 0.50, 0.5, 0.4), sec('b', 0.55, 0.5, 0.6)], 'sound', 0.1)['pairs'] == 0

    def test_settings_are_checked(self):
        assert AU.check(None)['margin'] == 0.1
        with pytest.raises(ValueError):
            AU.check(dict(s_ref=10))                                          # fixed scale needs both
        with pytest.raises(ValueError):
            AU.check(dict(s_ref=0, a_ref=10))
        with pytest.raises(ValueError):
            AU.check(dict(margin=2))


# ---------------------------------------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def rendered(tmp_path_factory):
    d = tmp_path_factory.mktemp('audit_pop')
    cfg = cfg_of(POP)
    P.render(cfg, d, 'x', score=False, midi=True, live=False)
    return cfg, d


class TestLoad:
    def test_folder_zip_and_combined_file_give_the_same_parts(self, rendered, tmp_path):
        cfg, d = rendered
        zp = tmp_path / 'x.zip'
        with zipfile.ZipFile(zp, 'w') as z:
            for f in sorted((d / 'x_midi').glob('*.mid')):
                z.write(f, f.name)
        a = AU.load(d / 'x_midi')
        b = AU.load(zp)
        c = AU.load(d / 'x_midi' / 'x_all_parts.mid')
        assert [p['name'] for p in a['parts']] == [p['name'] for p in b['parts']] == [p['name'] for p in c['parts']]
        assert [len(p['notes']) for p in a['parts']] == [len(p['notes']) for p in c['parts']]

    def test_per_part_files_alone_are_read(self, rendered, tmp_path):
        cfg, d = rendered
        for f in (d / 'x_midi').glob('x_0[1-3]_*.mid'):
            (tmp_path / f.name).write_bytes(f.read_bytes())
        m = AU.load(tmp_path)
        assert len(m['parts']) == 3

    def test_files_of_different_length_are_refused(self, tmp_path):
        (tmp_path / 'a.mid').write_bytes(midi_bytes([part('Pad', [(0, BT, 60)])], 2 * BT))
        (tmp_path / 'b.mid').write_bytes(midi_bytes([part('Bass', [(0, BT, 40)])], 4 * BT))
        with pytest.raises(ValueError, match='not one piece'):
            AU.load(tmp_path)

    def test_empty_and_wrong_sources(self, tmp_path):
        with pytest.raises(ValueError):
            AU.load(tmp_path)                                                 # no MIDI files
        (tmp_path / 'notes.txt').write_text('x')
        with pytest.raises(ValueError):
            AU.load(tmp_path / 'notes.txt')


# ---------------------------------------------------------------------------------------------------------
# the audit of a whole piece
# ---------------------------------------------------------------------------------------------------------
class TestAudit:
    def test_report_shape(self, rendered):
        cfg, d = rendered
        rep = AU.audit(cfg, AU.load(d / 'x_midi'))
        assert rep['piece']['bars'] == 80 and len(rep['bars']) == 80 and len(rep['sections']) == 8
        assert sum(s['bars'] for s in rep['sections']) == 80
        assert sum(p['bars'] for p in rep['phrases']) == 80
        assert rep['scale']['mode'] == 'range' and rep['scale']['s_hi'] > rep['scale']['s_lo'] and rep['scale']['a_hi'] > rep['scale']['a_lo']
        for k in ('sound', 'activity', 'energy', 'balance'):
            st = rep['stats'][k]
            assert set(st) >= {'bars', 'sections', 'plan_vs_curve', 'midi_vs_plan', 'r', 'rho', 'slope'}
            assert st['sections']['mae'] >= abs(st['sections']['bias']) - 1e-9
        row = rep['sections'][0]
        assert set(row['sound']) == {'target', 'plan', 'measured', 'residual'}
        assert row['sound']['residual'] == pytest.approx(row['sound']['measured'] - row['sound']['target'], abs=2e-3)
        # energy and balance are made from sound and activity the way the curves are
        b = rep['bars'][10]
        assert b['energy'] == pytest.approx((b['sound'] + b['activity']) / 2, abs=2e-3)
        assert b['balance'] == pytest.approx(b['sound'] - b['activity'], abs=2e-3)

    def test_it_follows_the_curves_in_direction(self, rendered):
        cfg, d = rendered
        rep = AU.audit(cfg, AU.load(d / 'x_midi'))
        assert rep['stats']['sound']['r'] > 0.4 and rep['stats']['activity']['r'] > 0.4      # direction, not size
        assert rep['ordering']['energy']['agreement'] > 0.6

    def test_the_response_table_shows_which_family_follows_which_curve(self, rendered):
        cfg, d = rendered
        rep = AU.audit(cfg, AU.load(d / 'x_midi'))
        r = {x['family']: x for x in rep['response']}
        assert r['pad']['S_by_sound'] == pytest.approx(3.0, abs=0.01) and r['pad']['S_by_activity'] == pytest.approx(0.0, abs=0.01)
        assert r['bass']['S_by_sound'] == pytest.approx(0.0, abs=0.01) and r['bass']['A_by_activity'] > 1
        assert r['seq']['A_by_activity'] > 10 and r['seq']['A_by_sound'] == pytest.approx(0.0, abs=0.01)

    def test_repeatable(self, rendered):
        cfg, d = rendered
        m = AU.load(d / 'x_midi')
        assert AU.audit(cfg, m) == AU.audit(copy.deepcopy(cfg), m)

    def test_fixed_scale(self, rendered):
        cfg, d = rendered
        rep = AU.audit(cfg, AU.load(d / 'x_midi'), dict(s_ref=12, a_ref=100))
        assert rep['scale'] == dict(mode='fixed', s_lo=0, s_hi=12, a_lo=0, a_hi=100) and rep['response'] is None
        b = rep['bars'][0]
        assert b['sound'] == pytest.approx(b['S'] / 12, abs=2e-3)

    def test_a_script_without_a_curve_is_refused_with_advice(self, tmp_path):
        cfg = cfg_of(NO_CURVE)
        P.render(cfg, tmp_path, 'm', score=False, midi=True, live=False)
        with pytest.raises(ValueError, match='no curve'):
            AU.audit(cfg, AU.load(tmp_path / 'm_midi'))

    def test_midi_from_another_script_is_refused(self, rendered):
        cfg, d = rendered
        other = cfg_of(POP, piece=dict(length='64'))
        with pytest.raises(ValueError, match='bars'):
            AU.audit(other, AU.load(d / 'x_midi'))

    def test_a_contour_that_ignores_the_curves_is_flagged(self, tmp_path):
        cfg = cfg_of(POP, orchestration=dict(contour='role'))
        P.render(cfg, tmp_path, 'r', score=False, midi=True, live=False)
        rep = AU.audit(cfg, AU.load(tmp_path / 'r_midi'))
        assert any('contour' in w for w in rep['warnings'])

    def test_drums_are_activity_only_by_default(self, tmp_path):
        cfg = cfg_of(POP, drums=dict(drummer=dict(enabled=True)))
        P.render(cfg, tmp_path, 'd', score=False, midi=True, live=False)
        m = AU.load(tmp_path / 'd_midi')
        rep = AU.audit(cfg, m)
        fam = {f['family']: f for f in rep['families']}
        assert 'drums' in fam and fam['drums']['A_mean'] > 0
        with_drums = AU.audit(cfg, m, dict(drums_in_sound=True))
        assert with_drums['sections'][2]['S_raw'] >= rep['sections'][2]['S_raw']

    def test_text_json_and_csv(self, rendered, tmp_path):
        cfg, d = rendered
        rep = AU.audit(cfg, AU.load(d / 'x_midi'))
        txt = AU.text(rep)
        for head in ('Sections', 'Agreement', 'Families', 'Response to the curves'):
            assert head in txt
        import json
        assert json.loads(json.dumps(rep))['piece']['bars'] == 80
        rows = AU.bars_csv(rep).strip().splitlines()
        assert len(rows) == 81 and rows[0].startswith('bar,section')

    def test_run_builds_and_audits_when_no_midi_is_given(self):
        rep = AU.run(POP)
        assert rep['piece']['bars'] == 80


# ---------------------------------------------------------------------------------------------------------
# the hook the reference builds use
# ---------------------------------------------------------------------------------------------------------
class TestCurvesOverride:
    def test_default_build_is_unchanged(self):
        cfg = cfg_of(POP)
        _, _, d1, p1 = P.build(cfg)
        _, _, d2, p2 = P.build(cfg, None)
        assert p1 == p2 and [len(x['notes']) for x in d1['parts']] == [len(x['notes']) for x in d2['parts']]

    def test_flat_curves_pin_the_plan_to_the_top_and_the_bottom(self):
        cfg = cfg_of(POP)
        cfg['orchestration']['randomness'] = 0
        ctx, *_ = P.build(cfg)
        n = ctx['curve']['plan']['bars']
        for v, level in ((1, 5), (0, 1)):
            flat = dict(sound=[v] * n, activity=[v] * n, energy=[v] * n, balance=[0] * n)
            _, _, _, plan = P.build(cfg, flat)
            assert {p['sound_level'] for p in plan} == {level} and {p['activity_level'] for p in plan} == {level}

    def test_the_override_works_for_a_script_with_no_curve(self):
        cfg = cfg_of(NO_CURVE)
        flat = dict(sound=[1] * 96, activity=[1] * 96, energy=[1] * 96, balance=[0] * 96)
        _, _, _, plan = P.build(cfg, flat)
        assert {p['activity_level'] for p in plan} <= {4, 5}
