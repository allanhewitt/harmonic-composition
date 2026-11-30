"""Chart style for the harmony stage: the chords are written by the user, section by section."""
import pytest
import harmonic_engine as H
import composition_generator as C
import piece as P

STRUCT = 'intro 8\nverse 16\nchorus 8\nverse 16\nchorus 8'
SONG = dict(composition='t', key='D major', tempo='112', meter='4/4', length='56', seed='7')
CHART = """
[intro]  Dadd94 Aadd94
[verse]  Dadd92 Aadd92 Gadd94
[chorus] Bm2 G2 D2 A/C#2
[chorus 2] Bm2 G2 D4
"""


def make(chart=CHART, key='D major', structure=STRUCT, **h):
    bars = sum(int(line.split()[1]) for line in structure.splitlines())
    song = dict(SONG, key=key, length=str(bars))
    return C.compose(song, dict(model='explicit', explicit=structure), dict(style='chart', chart=chart, **h))[1]


def runs(result, i):
    return [(r['chord_symbol'], r['duration_ticks'] // H.bar_ticks('4/4')) for r in H.chord_runs(result['events'])
            if r['section_index'] == i]


def test_chords_come_out_as_written_with_lengths_in_bars():
    r = make()
    assert runs(r, 0) == [('Dadd9', 4), ('Aadd9', 4)]
    assert runs(r, 2) == [('Bm', 2), ('G', 2), ('D', 2), ('A/C#', 2)]
    assert runs(r, 4) == [('Bm', 2), ('G', 2), ('D', 4)]          # [chorus 2] overrides [chorus] for the second chorus


def test_a_shorter_line_repeats_to_fill_the_section_and_repeats_are_identical():
    r = make()
    assert runs(r, 1) == [('Dadd9', 2), ('Aadd9', 2), ('Gadd9', 4)] * 2 == runs(r, 3)


def test_slash_bass_spelling_and_extensions():
    r = make(chart='[a] F#m72 A/C#2 Bb2 Ebm72', structure='a 8\na 8')
    ev = {e['chord_symbol']: e for e in r['events']}
    assert set(ev) == {'F#m7', 'A/C#', 'Bb', 'Ebm7'}
    assert ev['A/C#']['bass_pc'] == 1 and ev['A/C#']['root_pc'] == 9
    assert ev['Ebm7']['intervals'] == [0, 3, 7, 10] and ev['F#m7']['root_pc'] == 6


def test_diatonic_chords_get_degrees_and_others_stay_correct():
    r = make(chart='[a] D4 Bb2 Dm2', structure='a 8')
    assert r['events'][0]['roman'] == 'I'
    assert [e['chord_symbol'] for e in r['events']] == ['D', 'Bb', 'Dm'] and r['events'][2]['core_family'] == 'minor'


def test_long_lengths_units_and_repeat_counts():
    r = make(chart='[a] Am:16', structure='a 16')
    assert runs(r, 0) == [('Am', 16)]
    r = make(chart='R:2\n[a] Am4 F4', structure='a 4')               # four units a bar: two bars each
    assert runs(r, 0) == [('Am', 2), ('F', 2)]
    r = make(chart='[a] Am2 x2 F4', structure='a 8')
    assert runs(r, 0) == [('Am', 4), ('F', 4)]                      # xN repeats the chord before it


def test_chords_split_at_phrase_boundaries_only():
    r = make(chart='[a] Am8', structure='a 8')
    assert len(r['events']) == 2 and sum(e['duration_ticks'] for e in r['events']) == 8 * H.bar_ticks('4/4')


@pytest.mark.parametrize('chart,message', [
    ('[verse] Dadd94', 'no chords for intro'),
    ('[intro] Dadd94 Aadd93 [verse] D4 [chorus] D4', 'add up to 7 bars'),
    ('[intro] Dadd94 Aadd94 [verse] D3 [chorus] D4', 'add up to 3 bars'),
    ('[intro] Dadd94 Aadd94 [verse] D4 [verse] D4', 'appears twice'),
    ('Dadd94', 'Start the chart with a section heading'),
    ('[intro] Dadd9', 'needs a length'),
    ('[intro] Daug4', 'not supported'),
    ('[intro] Dwobble4', 'not supported'),
    ('[intro]', 'no chords'),
])
def test_mistakes_are_explained(chart, message):
    with pytest.raises(ValueError, match=message):
        make(chart=chart)


def test_chart_needed_for_chart_style():
    with pytest.raises(ValueError, match='needs a chart'):
        make(chart='')


def test_other_styles_ignore_the_chart_setting():
    a = C.compose(SONG, dict(model='verse_chorus'))[1]
    b = C.compose(SONG, dict(model='verse_chorus'), dict(chart='[a] Am4'))[1]
    assert a['events'] == b['events']


def test_whole_piece_from_a_chart_and_the_example_script(tmp_path):
    cfg = P.load(__file__.replace('tests/test_chart_harmony.py', 'pieces/examples/chart_pop_song.yaml'))
    cfg = P.merge(P.defaults(), cfg)
    ctx, result, doc, plan = P.build(cfg)
    assert doc['parts'] and result['settings']['style'] == 'chart'
    assert [s['identity'] for s in ctx['sections']] == ['intro', 'verse', 'chorus', 'verse', 'chorus', 'bridge', 'chorus', 'outro']
    P.render(cfg, tmp_path, 'c', score=False, midi=True)
    again = P.merge(P.defaults(), P.parse((tmp_path / 'c_resolved.yaml').read_text()))
    assert P.build(again)[1]['events'] == result['events']
