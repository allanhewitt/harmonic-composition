"""Curve library prototype: choice, hints, resolution and the proposal up to the structure stage."""
import json
import pytest

import curves as CV
import composition_generator as C

MODELS = ['verse_chorus', 'aaba', 'cyclic', 'through_composed', 'evolving', 'arch', 'modular', 'auto']


def _structure(model, seed=7, length=96, curve=None, **extra):
    return CV.propose(song=dict(seed=seed, length=length), structure=dict(model=model, **extra), curve=curve)


# --- library ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('entry', list(CV.SHAPES))
def test_shape_values_stay_in_range(entry):
    p = CV._params(entry)
    for t in [i / 50 for i in range(51)]:
        v = CV.shape_values(entry, t, p)
        for c in CV.CURVES:
            assert 0.0 <= v[c] <= 1.0, (entry, c, t, v[c])


def test_offered_gives_aligned_default_first_and_free_forms_the_creative_range():
    for model, default in CV.DEFAULT_BY_MODEL.items():
        assert CV.offered(model)[0] == default
    assert CV.offered('through_composed') == list(CV.CREATIVE)
    assert CV.offered('modular') == list(CV.CREATIVE)


# --- choice -------------------------------------------------------------------------------------------------

def test_none_gives_no_choice():
    assert CV.choose('verse_chorus', None, 1) is None
    assert CV.choose('verse_chorus', 'none', 1) is None


def test_auto_follows_the_form_model():
    for model, default in CV.DEFAULT_BY_MODEL.items():
        ch = CV.choose(model, 'auto', 3)
        assert set(ch['entries'].values()) == {default}


def test_auto_is_form_led_for_fixed_forms_and_shape_led_for_free_forms():
    for model in ('verse_chorus', 'aaba', 'cyclic'):
        assert CV.choose(model, 'auto', 3)['shape_led'] is False
    for model in ('through_composed', 'modular', 'auto'):
        ch = CV.choose(model, 'auto', 3)
        assert ch['shape_led'] is bool(ch['edges'])        # shape-led only where the shape has edges to offer


def test_shapes_without_edges_give_no_hints():
    for entry in ('ramp_up', 'ramp_down', 'slow_build'):
        ch = CV.choose('through_composed', entry, 3)
        assert ch['shape_led'] is False and ch['edges'] == []
    assert CV.choose('through_composed', 'two_peaks', 3)['shape_led'] is True


def test_random_is_reproducible_and_recorded():
    a = CV.choose('through_composed', 'random', 11)
    b = CV.choose('through_composed', 'random', 11)
    assert a == b
    assert a['mode'] == 'random' and a['entries']['sound'] in CV.SHAPES
    json.dumps(a)                                          # plain and serialisable
    assert any(CV.choose('through_composed', 'random', s)['entries']['sound'] != a['entries']['sound'] for s in range(20))


def test_named_entry_and_per_curve_dict():
    ch = CV.choose('through_composed', {'sound': 'plateau', 'activity': 'arch'}, 5)
    assert ch['mode'] == 'per_curve'
    assert ch['entries']['sound'] == 'plateau' and ch['entries']['activity'] == 'arch'
    assert ch['entries']['order'] in CV.ENTRIES            # missing curves follow auto


def test_unknown_inputs_raise():
    with pytest.raises(ValueError):
        CV.choose('verse_chorus', 'no_such_curve', 1)
    with pytest.raises(ValueError):
        CV.choose('verse_chorus', {'loudness': 'arch'}, 1)
    with pytest.raises(ValueError):
        CV.choose('through_composed', [{'entry': 'arch'}], 1)               # a chain needs two
    with pytest.raises(ValueError):
        CV.choose('through_composed', [{'entry': 'song_role'}, {'entry': 'arch'}], 1)


def test_chain_shares_are_normalised():
    ch = CV.choose('through_composed', [{'entry': 'ramp_up', 'share': 1}, {'entry': 'collapse', 'share': 3}], 2)
    assert ch['mode'] == 'chain'
    assert [round(c['share'], 2) for c in ch['chain']] == [0.25, 0.75]
    assert ch['edges'][0] == pytest.approx(0.25)           # the join is the strongest edge


# --- hints --------------------------------------------------------------------------------------------------

def test_hint_targets_are_per_identity_and_inside_the_piece():
    names = ['A', 'S2', 'S3', 'A', 'S2']
    hints = CV.hint_targets([0.2, 0.5, 0.7], names, 96)
    assert set(hints) <= set(names)
    assert all(0 < v <= 96 for v in hints.values())


def test_no_hints_means_no_targets():
    assert CV.hint_targets(None, ['A', 'B'], 96) == {}
    assert CV.hint_targets([], ['A', 'B'], 96) == {}


# --- proposal -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('model', MODELS)
def test_curve_none_leaves_the_structure_as_it_was(model):
    """The curve stage must not change what the structure stage proposes when it is switched off."""
    g = C.resolve_song(dict(C.SONG_DEFAULTS, seed=7, length=96))
    cfg = dict(C.STRUCTURE_DEFAULTS, model=model)
    rows, _ = C.structure_with_target(g, cfg, 0)
    assert _structure(model, curve=None)['structure'] == rows


@pytest.mark.parametrize('model', MODELS)
def test_fixed_forms_keep_their_structure_with_a_curve(model):
    if model in CV.FREE_FORMS:
        pytest.skip('free forms are shape-led and may change')
    assert _structure(model, curve='auto')['structure'] == _structure(model, curve=None)['structure']


@pytest.mark.parametrize('model', MODELS)
def test_plan_covers_every_bar_and_section(model):
    r = _structure(model, curve='auto')
    plan, rows = r['plan'], r['structure']
    assert plan['bars'] == r['song']['length'] == sum(s['bars'] for s in rows)
    for c in list(CV.CURVES) + ['energy']:
        assert len(plan['curves'][c]) == plan['bars']
        assert all(0 <= x <= 1 for x in plan['curves'][c])
    assert [s['index'] for s in plan['sections']] == [s['index'] for s in rows]
    assert all(set(CV.CURVES) | {'energy'} <= set(s) for s in plan['sections'])


@pytest.mark.parametrize('model', MODELS)
def test_energy_is_the_mean_of_sound_and_activity(model):
    cv = _structure(model, curve='auto')['plan']['curves']
    for e, s, a in zip(cv['energy'], cv['sound'], cv['activity']):
        assert e == pytest.approx((s + a) / 2, abs=0.002)


def test_song_role_puts_choruses_above_verses():
    plan = _structure('verse_chorus', curve='auto')['plan']
    by = {}
    for s in plan['sections']:
        by.setdefault(s['identity'], []).append(s['energy'])
    assert min(by['chorus']) > max(by['verse'])
    assert len(set(by['chorus'])) <= 2                     # repeats return to the same level


def test_free_form_shape_moves_the_section_boundaries():
    """A shape with edges steers where sections start; the same seed without a curve cuts elsewhere."""
    with_curve = _structure('through_composed', curve='two_peaks')['structure']
    without = _structure('through_composed', curve=None)['structure']
    assert [s['bars'] for s in with_curve] != [s['bars'] for s in without]
    assert sum(s['bars'] for s in with_curve) == sum(s['bars'] for s in without)


def test_proposals_are_reproducible():
    a = _structure('through_composed', curve='random', seed=21)
    b = _structure('through_composed', curve='random', seed=21)
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def test_chain_proposal_runs_and_joins_smoothly():
    r = _structure('through_composed', curve=[{'entry': 'ramp_up', 'share': 2}, {'entry': 'collapse', 'share': 1}])
    e = r['plan']['curves']['energy']
    assert max(abs(a - b) for a, b in zip(e, e[1:])) < 0.2


def test_proposal_stops_before_harmony():
    r = _structure('verse_chorus', curve='auto')
    assert set(r) == {'song', 'structure', 'curve', 'plan'}
    assert not any('chords' in s or 'progression' in s for s in r['structure'])


def test_summary_is_plain_text():
    text = CV.summary(_structure('verse_chorus', curve='auto'))
    assert 'song_role' in text and '—' not in text


# --- lead-ins -----------------------------------------------------------------------------------------------

def _vc(lead_in, curve='auto'):
    return CV.propose(song=dict(seed=7, length=96), structure=dict(model='verse_chorus'), curve=curve, lead_in=lead_in)


def _end_of(r, identity, occurrence, n=4):
    s = next(x for x in r['structure'] if x['identity'] == identity and x['occurrence'] == occurrence)
    b = s['start'] + s['bars']
    return {c: r['plan']['curves'][c][b - n:b] for c in CV.CURVES}


def test_lead_in_off_is_the_plain_steps():
    off = _vc('off')['plan']['curves']
    none = CV.propose(song=dict(seed=7, length=96), structure=dict(model='verse_chorus'), curve='auto', lead_in=None)['plan']['curves']
    assert off == none


def test_lead_in_does_not_change_the_structure():
    assert _vc('auto')['structure'] == _vc('off')['structure']


def test_verse_builds_into_chorus_with_activity_leading_sound():
    on, off = _end_of(_vc('auto'), 'verse', 1), _end_of(_vc('off'), 'verse', 1)
    assert on['activity'][-1] > on['activity'][-2] > off['activity'][-1]           # a rising build over the last two bars
    assert on['activity'][-2:] != off['activity'][-2:]
    assert on['activity'][-1] - off['activity'][-1] > 2 * (on['sound'][-1] - off['sound'][-1])   # activity leads
    assert on['activity'][:2] == off['activity'][:2]                                # nothing earlier than the lead-in


def test_bridge_dips_before_the_last_chorus():
    on, off = _end_of(_vc('auto'), 'bridge', 1), _end_of(_vc('off'), 'bridge', 1)
    assert on['sound'][-1] < off['sound'][-1] and on['activity'][-1] < off['activity'][-1]
    assert on['sound'][:-1] == off['sound'][:-1]


def test_lead_in_is_off_by_default_for_other_entries():
    a = _vc('auto', curve='song_aaba')
    b = _vc('off', curve='song_aaba')
    assert a['plan']['curves'] == b['plan']['curves']
    assert _vc('on', curve='song_aaba')['plan']['curves'] == b['plan']['curves']    # no section roles to key on


def test_overrides_switch_a_lead_in_off_or_change_it():
    verse_to_chorus = 2                                                              # position of the first chorus
    none = _vc(dict(overrides={verse_to_chorus: 'none'}))
    assert _end_of(none, 'verse', 1) == _end_of(_vc('off'), 'verse', 1)
    longer = _vc(dict(overrides={verse_to_chorus: 'build:3'}))
    assert _end_of(longer, 'verse', 1, 3)['activity'][0] != _end_of(_vc('off'), 'verse', 1, 3)['activity'][0]
    with pytest.raises(ValueError):
        _vc(dict(overrides={verse_to_chorus: 'swell'}))
    with pytest.raises(ValueError):
        _vc('sometimes')


def test_lead_in_never_runs_past_the_last_phrase_or_a_quarter_of_the_section():
    rows = [dict(index=0, identity='verse', occurrence=1, start=0, bars=4, phrases=[2, 2]),
            dict(index=1, identity='chorus', occurrence=1, start=4, bars=8, phrases=[4, 4])]
    plan = CV._lead_plan(rows, [0.4, 0.8], dict(bars=4, overrides={}))
    assert plan == {1: ('build', 1)}


def test_lead_in_is_recorded_in_the_choice():
    ch = _vc('auto')['curve']
    assert ch['lead_in'] == 'auto'
    json.dumps(ch)


# --- balance ------------------------------------------------------------------------------------------------

def _bal(balance, model='verse_chorus', curve='auto'):
    return CV.propose(song=dict(seed=7, length=96), structure=dict(model=model), curve=curve, balance=balance)


def test_balance_none_is_the_entrys_own_split():
    a = _bal(None)['plan']['curves']
    b = CV.propose(song=dict(seed=7, length=96), structure=dict(model='verse_chorus'), curve='auto')['plan']['curves']
    assert a == b


@pytest.mark.parametrize('balance', ['neutral', 'sustained', 'busy', 'sustained_to_busy', 'busy_to_sustained', 'alternate', 0.3, [0.4, -0.4, 0.0]])
def test_balance_keeps_energy_and_other_curves(balance):
    base, new = _bal(None)['plan']['curves'], _bal(balance)['plan']['curves']
    for e0, e1 in zip(base['energy'], new['energy']):
        assert e0 == pytest.approx(e1, abs=0.002)
    assert base['order'] == new['order'] and base['similarity'] == new['similarity']
    assert all(0 <= x <= 1 for c in ('sound', 'activity') for x in new[c])


def test_sustained_puts_sound_above_activity_and_busy_the_reverse():
    s = _bal('sustained')['plan']['curves']
    b = _bal('busy')['plan']['curves']
    mid = 40
    assert s['sound'][mid] > s['activity'][mid]
    assert b['activity'][mid] > b['sound'][mid]


def test_balance_is_limited_where_energy_is_near_the_ends():
    cv = _bal(1.0)['plan']['curves']
    for e, s, a in zip(cv['energy'], cv['sound'], cv['activity']):
        assert abs(s - a) <= 2 * min(e, 1 - e) + 0.003


def test_alternate_swings_between_sections_at_the_same_energy():
    r = _bal('alternate')
    secs = r['plan']['sections']
    assert secs[1]['balance'] * secs[2]['balance'] < 0
    assert abs(secs[1]['balance']) > 0.2


def test_slide_runs_the_length_of_the_piece():
    cv = _bal('sustained_to_busy', model='through_composed', curve='two_peaks')['plan']['curves']
    assert cv['balance'][3] > cv['balance'][-4]


def test_balance_is_recorded_and_validated():
    assert _bal('busy')['curve']['balance'] == 'busy'
    json.dumps(_bal([0.2, -0.2])['curve'])
    for bad in ('wobbly', 1.5, [0.2, 'x'], []):
        with pytest.raises(ValueError):
            _bal(bad)
