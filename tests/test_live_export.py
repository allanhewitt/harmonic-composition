"""Ableton Live Session export: clips per part per section, boundary policies, scene files, launch sheet, zip."""
import json
import os
import struct
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import harmonic_engine as H
import live_export as LV
import piece as P

SCRIPT = os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples', 'td_d_dorian_slow_evolution.yaml')
BT = 1920


def vlq(b, i):
    v = 0
    while True:
        c = b[i]
        i += 1
        v = (v << 7) | (c & 127)
        if not c & 128:
            return v, i


def read(path):
    """Tracks of a MIDI file as lists of (tick, status byte, data bytes); meta events as (tick, 0xFF, type, data)."""
    b = Path(path).read_bytes()
    assert b[:4] == b'MThd'
    n = struct.unpack('>H', b[10:12])[0]
    i, tracks = 14, []
    for _ in range(n):
        assert b[i:i + 4] == b'MTrk'
        ln = struct.unpack('>I', b[i + 4:i + 8])[0]
        j, end, tick, run, ev = i + 8, i + 8 + ln, 0, None, []
        while j < end:
            d, j = vlq(b, j)
            tick += d
            st = b[j]
            if st == 0xFF:
                t = b[j + 1]
                l, k = vlq(b, j + 2)
                ev.append((tick, 0xFF, t, b[k:k + l]))
                j = k + l
                continue
            if st & 128:
                run = st
                j += 1
            size = 1 if (run & 0xF0) in (0xC0, 0xD0) else 2
            ev.append((tick, run & 0xF0, b[j:j + size]))
            j += size
        tracks.append(ev)
        i = end
    return tracks


def ons(track):
    return [(e[0], e[2][0], e[2][1]) for e in track if e[1] == 0x90 and e[2][1] > 0]


def part(notes, kind=None, name='P'):
    return dict(id=name.lower(), name=name, kind=kind, channel=0, program=0, notes=notes)


def note(start, dur, pitch=60, vel=100):
    return dict(start=start, duration=dur, pitch=pitch, velocity=vel)


def cfg(**kw):
    return LV.check(kw)


SPANS = [(0, BT * 4), (BT * 4, BT * 8), (BT * 8, BT * 12)]


def test_defaults_and_validation():
    d = LV.check(None)
    assert d['enabled'] is False and d['boundary'] == 'carry' and d['per_part'] == {'drums': 'cut'}
    with pytest.raises(ValueError, match='carry, cut or trim'):
        LV.check({'boundary': 'fade'})
    with pytest.raises(ValueError, match='per_part'):
        LV.check({'per_part': {'bass': 'oops'}})
    with pytest.raises(ValueError, match='carry_velocity'):
        LV.check({'carry_velocity': 2})
    with pytest.raises(ValueError, match='negative'):
        LV.check({'trim_gap_ticks': -1})


def test_note_inside_a_section_is_unchanged():
    out = LV.split_notes(part([note(BT * 5, 480)]), SPANS, cfg(), [], BT)
    assert out[0] == [] and out[2] == []
    assert out[1] == [dict(start=BT, duration=480, pitch=60, velocity=100)]


def test_carry_splits_at_the_bar_line_and_restates():
    rep = []
    out = LV.split_notes(part([note(BT * 3, BT * 2)]), SPANS, cfg(), rep, BT)
    assert out[0] == [dict(start=BT * 3, duration=BT, pitch=60, velocity=100)]
    assert out[1] == [dict(start=0, duration=BT, pitch=60, velocity=85)]
    assert rep[0]['action'] == 'carried' and rep[0]['join'] == 1 and rep[0]['bar'] == 5


def test_carry_through_several_boundaries():
    rep = []
    out = LV.split_notes(part([note(BT * 3, BT * 6)]), SPANS, cfg(), rep, BT)
    assert [len(o) for o in out] == [1, 1, 1]
    assert out[1][0]['duration'] == BT * 4 and out[2][0]['duration'] == BT
    assert out[1][0]['velocity'] == 85 and out[2][0]['velocity'] == 85          # always the original velocity times the share
    assert [r['join'] for r in rep] == [1, 2]


def test_short_remainder_is_cut_not_restated():
    rep = []
    out = LV.split_notes(part([note(BT * 4 - 480, 480 + 100)]), SPANS, cfg(), rep, BT)
    assert out[0][0]['duration'] == 480 and out[1] == []
    assert rep[0]['action'].startswith('cut')


def test_cut_and_drums_default():
    drums = part([note(BT * 3, BT * 2, 36)], kind='drums', name='Drums')
    out = LV.split_notes(drums, SPANS, cfg(), [], BT)
    assert out[0][0]['duration'] == BT and out[1] == []
    other = LV.split_notes(part([note(BT * 3, BT * 2)]), SPANS, cfg(per_part={'P': 'cut'}), [], BT)
    assert other[1] == []


def test_trim_ends_early():
    out = LV.split_notes(part([note(BT * 3, BT * 2)]), SPANS, cfg(boundary='trim', trim_gap_ticks=30), [], BT)
    assert out[0][0]['duration'] == BT - 30 and out[1] == []


def test_last_section_note_is_cut_at_the_end():
    out = LV.split_notes(part([note(BT * 11, BT * 3)]), SPANS, cfg(), [], BT)
    assert out[2][0]['duration'] == BT


@pytest.fixture(scope='module')
def export(tmp_path_factory):
    d = tmp_path_factory.mktemp('live')
    c = P.load(SCRIPT)
    r = P.render(c, d, 'td', score=False, midi=True, live=True)
    return d, r


def test_clips_are_one_section_long_and_aligned(export):
    d, r = export
    man = json.load(open(d / 'td_live' / 'td_live_manifest.json'))
    assert len(man['scenes']) == len(r['result']['sections'])
    for sc, sec in zip(man['scenes'], r['result']['sections']):
        assert sc['start_bar'] == sec['start'] + 1 and sc['bars'] == sec['bars']
        for clip in sc['clips']:
            tr = read(d / 'td_live' / clip)
            assert tr[0][-1][0] == sec['bars'] * BT                  # the conductor ends on the section length
            body = tr[1]
            assert max(e[0] for e in body) == sec['bars'] * BT         # end anchor sits exactly on the section end
            assert all(t < sec['bars'] * BT for t, _, _ in ons(body))
            assert any(e[1] == 0xFF and e[2] == 0x51 for e in tr[0])   # tempo travels with the clip


def test_scene_files_hold_every_part(export):
    d, r = export
    man = json.load(open(d / 'td_live' / 'td_live_manifest.json'))
    for sc in man['scenes']:
        tr = read(d / 'td_live' / sc['scene_file'])
        assert len(tr) == 1 + len(man['parts'])


def test_carry_conserves_note_content(export):
    d, r = export
    man = json.load(open(d / 'td_live' / 'td_live_manifest.json'))
    carried = sum(1 for n in man['boundary_notes'] if n['action'] == 'carried')
    clip_ons = 0
    for sc in man['scenes']:
        for clip in sc['clips']:
            clip_ons += len(ons(read(d / 'td_live' / clip)[1]))
    whole = sum(len(p['notes']) for p in r['doc']['parts'])
    assert clip_ons == whole + carried


def test_zip_uses_relative_paths_and_holds_everything(export):
    d, _ = export
    with zipfile.ZipFile(d / 'td_live.zip') as z:
        names = z.namelist()
    assert 'td_live_manifest.json' in names and 'td_launch_sheet.md' in names
    assert any(n.startswith('parts/01 ') for n in names) and any(n.startswith('scenes/') for n in names)
    assert not any(n.startswith('/') or '..' in n for n in names)


def test_launch_sheet_lists_scenes_and_steps(export):
    d, _ = export
    text = (d / 'td_live' / 'td_launch_sheet.md').read_text()
    assert '## Scenes' in text and '## Set-up in Live' in text and 'verse 1' in text and '## Boundary notes' in text


def test_arrange_files_are_unchanged_by_the_session_export(export, tmp_path):
    d, r = export
    c = P.load(SCRIPT)
    P.render(c, tmp_path, 'td', score=False, midi=True, live=False)
    for f in sorted((tmp_path / 'td_midi').iterdir()):
        assert f.read_bytes() == (d / 'td_midi' / f.name).read_bytes()
    assert not (tmp_path / 'td_live').exists() and not (tmp_path / 'td_live.zip').exists()


def test_off_by_default_and_script_switch(tmp_path):
    c = P.load(SCRIPT)
    assert c['live']['enabled'] is False
    c['live']['enabled'] = True
    P.render(c, tmp_path, 'td', score=False, midi=False)
    assert (tmp_path / 'td_live.zip').exists()


def test_silent_parts_get_empty_clips_by_default(tmp_path):
    c = P.load(SCRIPT)
    c['live']['enabled'] = True
    P.render(c, tmp_path, 'td', score=False, midi=False)
    man = json.load(open(tmp_path / 'td_live' / 'td_live_manifest.json'))
    assert all(len(sc['clips']) == len(man['parts']) for sc in man['scenes'])
    empty = [cl for sc in man['scenes'] for cl in sc['clips'] if not ons(read(tmp_path / 'td_live' / cl)[1])]
    assert empty                                              # the trial piece has a part that is silent somewhere
    tr = read(tmp_path / 'td_live' / empty[0])
    assert max(e[0] for e in tr[1]) == tr[0][-1][0] > 0       # still exactly one section long


def test_launch_sheet_counts_clips_with_notes(tmp_path):
    c = P.load(SCRIPT)
    c['live']['enabled'] = True
    P.render(c, tmp_path, 'td', score=False, midi=False)
    man = json.load(open(tmp_path / 'td_live' / 'td_live_manifest.json'))
    assert any(sc['sounding'] < len(sc['clips']) for sc in man['scenes'])
    assert '| With notes |' in (tmp_path / 'td_live' / 'td_launch_sheet.md').read_text()


def _kinds(path):
    return {e[1] for tr in read(path) for e in tr if e[1] != 0xFF}


def test_session_clips_send_no_program_change_by_default(tmp_path):
    c = P.load(SCRIPT)
    c['live']['enabled'] = True
    P.render(c, tmp_path, 'td', score=False, midi=True)
    man = json.load(open(tmp_path / 'td_live' / 'td_live_manifest.json'))
    for sc in man['scenes']:
        for clip in sc['clips']:
            assert 0xC0 not in _kinds(tmp_path / 'td_live' / clip)           # no patch change at a clip launch
        assert 0xC0 not in _kinds(tmp_path / 'td_live' / sc['scene_file'])
    assert 0xC0 not in _kinds(next((tmp_path / 'td_midi').glob('*_01_*.mid')))   # nor do the Arrange files


def test_program_change_and_expression_can_be_switched(tmp_path):
    c = P.load(SCRIPT)
    c['live'].update(enabled=True, program_change=True)
    P.render(c, tmp_path, 'td', score=False, midi=False)
    man = json.load(open(tmp_path / 'td_live' / 'td_live_manifest.json'))
    clip = next(cl for sc in man['scenes'] for cl in sc['clips'] if 'Bass' in cl)
    assert 0xC0 in _kinds(tmp_path / 'td_live' / clip)
    c['live'].update(program_change=False, expression=False)   # also the defaults
    P.render(c, tmp_path, 'td2', score=False, midi=False)
    k = _kinds(tmp_path / 'td2_live' / clip)
    assert 0xC0 not in k and 0xB0 not in k


def test_expression_is_opt_in_for_session_clips(tmp_path):
    c = P.load(SCRIPT)
    c['live'].update(enabled=True)
    P.render(c, tmp_path, 'off', score=False, midi=False)
    man = json.load(open(tmp_path / 'off_live' / 'off_live_manifest.json'))
    clip = next(cl for sc in man['scenes'] for cl in sc['clips'] if 'Bass' in cl)
    assert 0xB0 not in _kinds(tmp_path / 'off_live' / clip)
    c['live'].update(expression=True)
    P.render(c, tmp_path, 'on', score=False, midi=False)
    assert 0xB0 in _kinds(tmp_path / 'on_live' / clip)


def test_arrange_files_carry_no_patch_or_expression_unless_asked(tmp_path):
    c = P.load(SCRIPT)
    P.render(c, tmp_path, 'a', score=False, midi=True)
    k = _kinds(next((tmp_path / 'a_midi').glob('*_01_*.mid')))
    assert 0xC0 not in k and 0xB0 not in k and 0xE0 in k                       # the end anchor stays
    c['output'].update(program_change=True, expression=True, anchor=False)
    P.render(c, tmp_path, 'b', score=False, midi=True)
    k = _kinds(next((tmp_path / 'b_midi').glob('*_01_*.mid')))
    assert 0xC0 in k and 0xB0 in k and 0xE0 not in k


def test_empty_clips_can_be_switched_off(tmp_path):
    c = P.load(SCRIPT)
    c['live'].update(enabled=True, empty_clips=False)
    P.render(c, tmp_path, 'td', score=False, midi=False)
    man = json.load(open(tmp_path / 'td_live' / 'td_live_manifest.json'))
    assert any(len(sc['clips']) < len(man['parts']) for sc in man['scenes'])


def test_unknown_live_setting_policy_is_reported(tmp_path):
    c = P.load(SCRIPT)
    c['live'].update(enabled=True, boundary='fade')
    with pytest.raises(ValueError, match='live.boundary'):
        P.render(c, tmp_path, 'td', score=False, midi=False)
