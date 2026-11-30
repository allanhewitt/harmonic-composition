"""Loop style for the harmony stage: held chord loops in the home key. Off by default; the song style is unchanged."""
import pytest
import harmonic_engine as H
import composition_generator as C
import piece as P

SONG = dict(composition='t', key='A minor', tempo='100', meter='4/4', length='64', seed='7')


def make(style='loop', key='A minor', model='verse_chorus', **h):
    song = dict(SONG, key=key)
    return C.compose(song, dict(model=model), dict(style=style, **h))[1]


def chords(result, section=None):
    runs = H.chord_runs(result['events'])
    return [r['chord_symbol'] for r in runs if section is None or r['section_index'] == section]


def test_song_style_is_the_default_and_unchanged():
    a = C.compose(SONG, dict(model='verse_chorus'))[1]
    b = C.compose(SONG, dict(model='verse_chorus'), dict(style='song'))[1]
    assert a['events'] == b['events'] and a['settings']['style'] == 'song'


@pytest.mark.parametrize('key', ['C major', 'A minor', 'D dorian', 'G mixolydian'])
def test_loop_covers_the_structure_in_the_home_key(key):
    r = make(key=key)
    bt = H.bar_ticks('4/4')
    assert sum(e['duration_ticks'] for e in r['events']) == 64 * bt
    assert all(k == r['keys'][0] for k in r['keys']) and r['keys'][0] == key
    assert r['events'][-1]['token'] == '1'


@pytest.mark.parametrize('key', ['C lydian', 'E phrygian', 'B locrian'])
def test_other_modes_are_refused_clearly(key):
    with pytest.raises(ValueError, match='Style loop supports'):
        make(key=key)


def test_same_loop_in_every_new_section_by_default():
    r = make(model='verse_chorus')
    loops = {r['section_info'][i]['loop'] for i in r['section_info'] if r['section_info'][i].get('loop')}
    assert len(loops) == 1
    assert chords(r, 1) == chords(r, 2)          # verse and chorus share the loop


def test_vary_gives_new_sections_different_loops():
    r = make(model='verse_chorus', loop_sections='vary')
    ids = [r['section_info'][i]['loop'] for i in sorted(r['section_info']) if r['section_info'][i].get('loop')]
    assert len(set(ids)) == len(ids) > 1


def test_named_loop_and_custom_loop():
    r = make(loop='tonic_flat_seventh')
    assert chords(r, 1)[:2] == ['Am', 'G']
    r = make(loop='1:2 4:2 b7:4', key='C major')
    assert chords(r, 1)[:3] == ['C', 'F', 'Bb']
    assert [(x['chord_symbol'], x['duration_ticks'] // H.bar_ticks('4/4')) for x in H.chord_runs(r['events'])][:3] \
        == [('C', 2), ('F', 2), ('Bb', 4)]


@pytest.mark.parametrize('bad', ['nonsense', '9:4', '1:0', '1:x', ''])
def test_bad_loops_are_refused(bad):
    with pytest.raises(ValueError):
        H.resolve_settings(dict(style='loop', loop=bad))


def test_colour_choices():
    assert all(c.endswith('add9') for c in chords(make(loop_colour='add9')))
    assert all(c.endswith('sus2') for c in chords(make(loop_colour='sus2')))
    assert not any('add9' in c or 'sus' in c for c in chords(make()))
    with pytest.raises(ValueError):
        H.resolve_settings(dict(loop_colour='lush'))


def test_reproducible_and_variants_change_the_pick():
    assert make()['events'] == make()['events']
    picks = set()
    for v in range(8):
        r = C.compose(SONG, dict(model='verse_chorus'), dict(style='loop'), harmony_variant=v)[1]
        picks.add(r['section_info'][0]['loop'])
    assert len(picks) > 1


def test_loop_chords_are_held_for_whole_bars_and_split_only_at_phrases():
    r = make()
    bt = H.bar_ticks('4/4')
    assert all(e['duration_ticks'] % bt == 0 for e in r['events'])
    assert min(x['duration_ticks'] for x in H.chord_runs(r['events'])) >= bt


def test_loop_style_through_the_whole_piece(tmp_path):
    cfg = P.merge(P.defaults(), dict(piece=dict(title='loop', key='A minor', length=64, seed=5),
                                     harmony=dict(style='loop', loop_colour='add9'), curve=dict(curve='auto')))
    ctx, result, doc, plan = P.build(cfg)
    assert doc['parts'] and result['settings']['style'] == 'loop'
    out = P.render(cfg, tmp_path, 'loop', score=False, midi=True)
    assert 'style: loop' in (tmp_path / 'loop_resolved.yaml').read_text()
    again = P.merge(P.defaults(), P.parse((tmp_path / 'loop_resolved.yaml').read_text()))
    assert P.build(again)[1]['events'] == result['events']
