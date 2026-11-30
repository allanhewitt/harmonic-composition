"""The curve stage inside the generator: off by default, recorded when on, carried by the script and the API."""
import copy
import pytest
import composition_generator as C
import piece as P

SONG = dict(composition='t', key='C major', tempo='100', meter='4/4', length='64', seed='7')


def strip(ctx):
    return {k: v for k, v in ctx.items() if k != 'curve'}


@pytest.mark.parametrize('model', ['verse_chorus', 'aaba', 'cyclic', 'through_composed', 'modular', 'arch', 'evolving'])
def test_no_curve_leaves_compose_unchanged(model):
    st = dict(model=model)
    a, ra = C.compose(SONG, st)
    for off in (None, {}, dict(curve='none'), dict(curve='none', lead_in='auto', balance='none')):
        b, rb = C.compose(SONG, st, curve=off)
        assert b == a and 'curve' not in b and rb == ra


def test_curve_adds_plan_to_context():
    ctx, _ = C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='auto'))
    c = ctx['curve']
    assert c['choice']['mode'] and c['plan']['bars'] == ctx['global_parameters']['length']
    assert len(c['plan']['sections']) == len(ctx['sections'])
    assert len(c['plan']['curves']['energy']) == c['plan']['bars']


def test_form_led_curve_keeps_the_structure():
    plain, _ = C.compose(SONG, dict(model='verse_chorus'))
    withc, _ = C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='auto', lead_in='auto', balance='sustained'))
    assert withc['sections'] == plain['sections'] and strip(withc) == plain


def test_curve_is_reproducible_and_lead_in_balance_pass_through():
    s = dict(curve='song_role', lead_in='off', balance='busy')
    a, _ = C.compose(SONG, dict(model='verse_chorus'), curve=s)
    b, _ = C.compose(SONG, dict(model='verse_chorus'), curve=s)
    assert a['curve'] == b['curve']
    assert a['curve']['choice']['balance'] == 'busy'
    assert not a['curve']['choice']['lead_in'] or a['curve']['choice']['lead_in'] in ('off', 'none', None)


def test_bad_curve_names_are_errors():
    with pytest.raises(ValueError):
        C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='nonsense'))
    with pytest.raises(ValueError):
        C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='auto', balance='nonsense'))


def test_script_defaults_are_off_and_section_is_known():
    assert 'curve' in P.SECTIONS
    assert P.defaults()['curve'] == dict(curve='none', lead_in='auto', balance='none', levels='', glide=2)
    cfg = P.parse('piece: {title: x}\ncurve: {curve: auto}\n')
    assert cfg['curve']['curve'] == 'auto' and cfg['curve']['balance'] == 'none'


def test_resolved_script_records_the_choice_and_reloads():
    cfg = P.parse('piece: {title: x, length: 48, seed: 3}\nstructure: {model: verse_chorus}\ncurve: {curve: auto}\n')
    ctx, result = C.compose(dict(composition='x', key='C major', tempo='100', meter='4/4', length='48', seed='3'),
                            cfg['structure'], cfg['harmony'], curve=cfg['curve'])
    out = P.resolve(cfg, ctx, result)
    assert out['curve']['curve'] == 'auto' and out['curve']['chosen']['mode']
    again = P.parse(P.dump(out))
    assert again['curve']['chosen'] == out['curve']['chosen']
    ctx2, _ = C.compose(dict(composition='x', key='C major', tempo='100', meter='4/4', length='48', seed='3'),
                        again['structure'], again['harmony'], curve=again['curve'])
    assert ctx2['curve'] == ctx['curve']


def test_piece_output_is_identical_with_curve_off():
    base = P.parse('piece: {title: x, length: 64, seed: 5}\nstructure: {model: verse_chorus}\n')
    on = copy.deepcopy(base)
    on['curve']['curve'] = 'auto'
    ctx0, res0, doc0, plan0 = P.build(base)
    ctx1, res1, doc1, plan1 = P.build(on)
    assert strip(ctx1) == ctx0 and plan0 == plan1
    assert [p['notes'] for p in doc0['parts']] == [p['notes'] for p in doc1['parts']]   # the density plan does not follow yet


def test_lead_in_none_is_accepted_as_off():
    a, _ = C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='song_role', lead_in='none'))
    b, _ = C.compose(SONG, dict(model='verse_chorus'), curve=dict(curve='song_role', lead_in='off'))
    assert a['curve']['plan'] == b['curve']['plan']


def _plan_for(extra):
    cfg = P.parse('piece: {title: x, length: 64, seed: 5}\nstructure: {model: verse_chorus}\n' + extra)
    return P.build(cfg)


def test_density_plan_follows_the_energy_curve():
    ctx, _, _, plan = _plan_for('curve: {curve: song_role}\norchestration: {contour: curve, randomness: 0, phrase_changes: 1}\n')
    energy = ctx['curve']['plan']['curves']['energy']
    levels = [p['level'] for p in plan]
    assert all(abs(x - y) <= 1 for x, y in zip(levels, levels[1:]))      # one step per phrase, as for every contour
    e = [energy[p['bar']] for p in plan]
    med = sorted(e)[len(e) // 2]
    hi = [lv for lv, x in zip(levels, e) if x > med]
    lo = [lv for lv, x in zip(levels, e) if x <= med]
    assert sum(hi) / len(hi) > sum(lo) / len(lo) + 0.5                  # busier phrases get higher levels


def test_density_curve_contour_needs_a_curve():
    with pytest.raises(ValueError, match='overall curve'):
        _plan_for('orchestration: {contour: curve}\n')


def test_density_plan_default_is_unchanged_by_choosing_a_curve():
    _, _, _, off = _plan_for('')
    _, _, _, on = _plan_for('curve: {curve: song_role}\n')
    assert off == on                                                    # contour stays role unless asked


def test_split_equals_energy_when_curves_are_equal():
    a = _plan_for('curve: {curve: song_role, balance: neutral}\norchestration: {contour: curve}\n')[3]
    b = _plan_for('curve: {curve: song_role, balance: neutral}\norchestration: {contour: curve_split}\n')[3]
    assert [p['level'] for p in a] == [p['level'] for p in b]
    assert all(p['sound_level'] == p['activity_level'] for p in b)


def test_split_follows_balance():
    ctx, _, _, plan = _plan_for('curve: {curve: song_role, balance: sustained}\n'
                                'orchestration: {contour: curve_split, randomness: 0, phrase_changes: 1}\n')
    snd = sum(p['sound_level'] for p in plan) / len(plan)
    act = sum(p['activity_level'] for p in plan) / len(plan)
    assert snd > act + 0.3                                              # sustained: sound leads, activity follows


def test_split_changes_what_families_play():
    _, _, doc_a, _ = _plan_for('curve: {curve: song_role, balance: sustained}\norchestration: {contour: curve}\n')
    _, _, doc_b, _ = _plan_for('curve: {curve: song_role, balance: sustained}\norchestration: {contour: curve_split}\n')
    notes = lambda d, pid: len(next(p for p in d['parts'] if p['id'] == pid)['notes'])
    assert notes(doc_a, 'bass') != notes(doc_b, 'bass') or notes(doc_a, 'pad3') != notes(doc_b, 'pad3')


def test_legacy_contours_do_not_gain_split_keys():
    plan = _plan_for('')[3]
    assert all('sound_level' not in p for p in plan)


def test_compose_structure_is_the_first_part_of_compose():
    for curve in (None, dict(curve='auto')):
        ctx = C.compose_structure(SONG, dict(model='verse_chorus'), curve=curve)
        full, _ = C.compose(SONG, dict(model='verse_chorus'), curve=curve)
        assert ctx == full


def test_stage_variants_default_to_zero_and_reach_the_build():
    cfg = P.merge(P.defaults(), {})
    assert cfg['stages'] == dict(structure_variant=0, harmony_variant=0) and P.stage_variants(cfg) == (0, 0)
    a = P.preview(P.merge(P.defaults(), dict(piece=dict(title='t', length=64, seed=3))), 'structure')['ctx']['sections']
    b = P.preview(P.merge(P.defaults(), dict(piece=dict(title='t', length=64, seed=3), stages=dict(structure_variant=1))), 'structure')['ctx']['sections']
    c, _ = C.compose(dict(composition='t', key='C major', tempo='100', meter='4/4', length='64', seed='3'),
                     P.defaults()['structure'], structure_variant=1)
    assert b == c['sections'] and isinstance(a, list)
