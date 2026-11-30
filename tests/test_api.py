"""API tests for the web server (FastAPI TestClient). Score engraving is checked only when LilyPond is installed."""
import base64
import importlib
import shutil

import pytest
import yaml
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('HC_DATA_DIR', str(tmp_path))
    monkeypatch.delenv('HC_PASSWORD', raising=False)
    import server
    importlib.reload(server)
    return TestClient(server.app)


def test_health_and_index(client):
    h = client.get('/health').json()
    assert h['status'] == 'ok' and h['engine']
    r = client.get('/')
    assert r.status_code == 200 and 'Harmonic Composition' in r.text
    assert client.get('/static/app.js').status_code == 200


def test_schema_fields_point_into_defaults(client):
    s = client.get('/api/schema').json()
    defaults = s['defaults']
    assert defaults['harmony']['rates'] == ['1/2', '1']
    optional = {'density.parts.pad3', 'density.parts.tenor', 'density.parts.alto', 'density.parts.descant'}
    for sec in s['sections']:
        for f in sec['fields']:
            if f['path'] in optional or (f['path'].startswith('density.parts.') and sec['id'].startswith('seq_')):
                continue
            node = defaults
            for k in f['path'].split('.'):
                assert k in node, f['path']
                node = node[k]
            if f['type'] == 'select':
                assert str(node) in [str(c[0]) for c in f['choices']], (f['path'], node)


def test_script_round_trip(client):
    ex = client.get('/api/examples').json()
    assert 'night_transit' in ex
    text = client.get('/api/examples/night_transit').json()['yaml']
    cfg = client.post('/api/script/parse', json={'yaml': text}).json()['config']
    assert cfg['piece']['key'] == 'A minor' and cfg['harmony']['rates'] == ['1/4', '1/2']
    again = client.post('/api/script/parse', json={'yaml': client.post('/api/script/dump', json={'config': cfg}).json()['yaml']}).json()['config']
    assert again == cfg


def test_parse_errors_are_400(client):
    r = client.post('/api/script/parse', json={'yaml': 'melody: {}\n'})
    assert r.status_code == 400 and 'Unknown' in r.json()['detail']
    assert client.post('/api/script/parse', json={'yaml': 'harmony: {}\n'}).status_code == 400


def test_generate_and_fetch_files(client):
    text = client.get('/api/examples/night_transit').json()['yaml']
    cfg = client.post('/api/script/parse', json={'yaml': text}).json()['config']
    cfg['density']['keep'] = 70
    r = client.post('/api/generate', json={'config': cfg, 'score': True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['bars'] >= 48 and body['plan'] and body['chart'].strip()
    ids = {p['id'] for p in body['parts']}
    assert ids == {'pad2', 'pad3', 'bass', 'tenor', 'alto', 'descant', 'm960', 'euclid', 'poly', 'tb303', 'turing', 'metro',
                       'marbles', 'rene', 'nodal'}
    z = client.get(f"/runs/{body['run']}/{body['files']['midi_zip']}")
    assert z.status_code == 200 and z.content[:2] == b'PK'
    lz = client.get(f"/runs/{body['run']}/{body['files']['live_zip']}")                    # the Session export
    assert lz.status_code == 200 and lz.content[:2] == b'PK'
    sheet = client.get(f"/runs/{body['run']}/{body['files']['launch_sheet']}")
    assert sheet.status_code == 200 and '## Scenes' in sheet.text
    res = client.get(f"/runs/{body['run']}/{body['files']['resolved']}")
    assert yaml.safe_load(res.text)['density']['keep'] == 70
    if shutil.which('lilypond'):
        assert body['files'].get('score_pdf')
        pdf = client.get(f"/runs/{body['run']}/{body['files']['score_pdf']}")
        assert pdf.content[:4] == b'%PDF'
        if shutil.which('pdftoppm'):
            assert body['pages'] and client.get(f"/runs/{body['run']}/{body['pages'][0]}").content[:4] == b'\x89PNG'


def test_generate_error_is_400(client):
    cfg = client.get('/api/schema').json()['defaults']
    cfg['piece']['length'] = '8'
    cfg['structure']['model'] = 'verse_chorus'
    r = client.post('/api/generate', json={'config': cfg, 'score': False})
    assert r.status_code == 400 and r.json()['detail']


def test_run_files_cannot_escape(client):
    assert client.get('/runs/../etc/passwd').status_code == 404
    assert client.get('/runs/20260101-000000-abcd/..%2F..%2Fx').status_code == 404
    assert client.get('/runs/nonsense/x').status_code == 404


def test_save_and_list_pieces(client):
    text = client.get('/api/examples/night_transit').json()['yaml']
    assert client.put('/api/pieces/My piece 1', json={'yaml': text}).status_code == 200
    names = [p['name'] for p in client.get('/api/pieces').json()]
    assert names == ['My piece 1']
    assert client.get('/api/pieces/My piece 1').json()['yaml'] == text
    assert client.put('/api/pieces/../bad', json={'yaml': text}).status_code in (400, 404)
    assert client.put('/api/pieces/bad', json={'yaml': 'melody: 1'}).status_code == 400


def test_basic_auth(tmp_path, monkeypatch):
    monkeypatch.setenv('HC_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('HC_USERNAME', 'allan')
    monkeypatch.setenv('HC_PASSWORD', 'secret')
    import server
    importlib.reload(server)
    c = TestClient(server.app)
    assert c.get('/health').status_code == 200
    assert c.get('/').status_code == 401
    good = base64.b64encode(b'allan:secret').decode()
    bad = base64.b64encode(b'allan:nope').decode()
    assert c.get('/', headers={'Authorization': f'Basic {good}'}).status_code == 200
    assert c.get('/', headers={'Authorization': f'Basic {bad}'}).status_code == 401
    monkeypatch.delenv('HC_PASSWORD')


def test_export_copy_and_failure(tmp_path, monkeypatch):
    monkeypatch.setenv('HC_DATA_DIR', str(tmp_path / 'local'))
    monkeypatch.delenv('HC_PASSWORD', raising=False)
    import server
    for target, ok in ((tmp_path / 'vault' / 'Runs', True), (tmp_path / 'blocker', False)):
        if not ok:
            target.write_text('a file where a folder should be')
        monkeypatch.setenv('HC_EXPORT_DIR', str(target))
        importlib.reload(server)
        c = TestClient(server.app)
        cfg = c.get('/api/schema').json()['defaults']
        cfg['lines']['enabled'] = False
        r = c.post('/api/generate', json={'config': cfg, 'score': False})
        assert r.status_code == 200, r.text
        body = r.json()
        assert (tmp_path / 'local' / 'runs' / body['run'] / body['files']['midi_zip']).exists()
        if ok:
            assert body['exported'] and not body['export_error']
            copied = list((tmp_path / 'vault' / 'Runs').iterdir())[0]
            assert (copied / body['files']['midi_zip']).exists()
        else:
            assert body['export_error'] and not body['exported']
    monkeypatch.delenv('HC_EXPORT_DIR')


def test_pieces_folder_unavailable(tmp_path, monkeypatch):
    blocker = tmp_path / 'blocked'
    blocker.write_text('x')
    monkeypatch.setenv('HC_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('HC_PIECES_DIR', str(blocker / 'Pieces'))
    monkeypatch.delenv('HC_PASSWORD', raising=False)
    import server
    importlib.reload(server)
    c = TestClient(server.app)
    assert c.get('/api/pieces').json() == []
    r = c.put('/api/pieces/x', json={'yaml': 'piece: {key: C major}\n'})
    assert r.status_code == 500 and 'Download script' in r.json()['detail']
    monkeypatch.delenv('HC_PIECES_DIR')


def test_curves_are_off_by_default_and_returned_when_chosen(client):
    s = client.get('/api/schema').json()
    assert s['defaults']['curve']['curve'] == 'none' and any(sec['id'] == 'curve' for sec in s['sections'])
    cfg = s['defaults']
    cfg['piece']['length'] = '64'
    cfg['structure']['model'] = 'verse_chorus'
    off = client.post('/api/generate', json={'config': cfg, 'score': False}).json()
    assert off['curves'] is None
    cfg['curve']['curve'] = 'auto'
    on = client.post('/api/generate', json={'config': cfg, 'score': False})
    assert on.status_code == 200, on.text
    c = on.json()['curves']
    assert c['bars'] == on.json()['bars'] and len(c['curves']['energy']) == c['bars'] and c['sections']
    assert on.json()['chart'] == off['chart']                      # the curve does not change the harmony yet
    res = client.get(f"/runs/{on.json()['run']}/{on.json()['files']['resolved']}")
    assert yaml.safe_load(res.text)['curve']['chosen']['mode']


def test_density_follows_the_curve_when_asked(client):
    cfg = client.get('/api/schema').json()['defaults']
    cfg['piece']['length'] = '64'
    cfg['structure']['model'] = 'verse_chorus'
    cfg['orchestration']['contour'] = 'curve'
    bad = client.post('/api/generate', json={'config': cfg, 'score': False})
    assert bad.status_code == 400 and 'curve' in bad.json()['detail']
    cfg['curve']['curve'] = 'song_role'
    ok = client.post('/api/generate', json={'config': cfg, 'score': False})
    assert ok.status_code == 200, ok.text
    assert ok.json()['curves']['density'] == 'curve' and ok.json()['plan']


def _staged_config(**over):
    cfg = dict(piece=dict(title='stages', length=64, seed=7), curve=dict(curve='auto'),
               orchestration=dict(contour='curve_split'))
    cfg.update(over)
    return cfg


def test_preview_structure_returns_sections_curves_and_plan(client):
    r = client.post('/api/preview', json=dict(config=_staged_config(), stage='structure')).json()
    assert r['stage'] == 'structure' and r['bars'] == 64
    assert sum(s['bars'] for s in r['sections']) == 64
    assert all(sum(s['phrases']) == s['bars'] for s in r['sections'])
    assert r['curves']['density'] == 'curve_split' and len(r['curves']['curves']['energy']) == 64
    assert r['plan'][0]['bar'] == 1 and 'sound_level' in r['plan'][0]
    assert 'chart' not in r


def test_preview_without_curve_still_shows_structure(client):
    r = client.post('/api/preview', json=dict(config=dict(piece=dict(title='x', length=64, seed=3)), stage='structure')).json()
    assert r['curves'] is None and r['plan'] and r['sections']


def test_preview_harmony_returns_chord_chart(client):
    r = client.post('/api/preview', json=dict(config=_staged_config(), stage='harmony')).json()
    assert r['stage'] == 'harmony' and r['chart'] and 'plan' not in r


def test_preview_bad_stage_is_a_clear_error(client):
    r = client.post('/api/preview', json=dict(config=_staged_config(), stage='parts'))
    assert r.status_code == 400 and 'stage' in r.json()['detail']


def test_preview_is_reproducible_and_variants_change_it(client):
    def sections(cfg):
        r = client.post('/api/preview', json=dict(config=cfg, stage='structure')).json()
        return [(s['identity'], s['bars'], tuple(s['phrases'])) for s in r['sections']]
    base = sections(_staged_config())
    assert sections(_staged_config()) == base
    others = [sections(_staged_config(stages=dict(structure_variant=v))) for v in range(1, 6)]
    assert any(o != base for o in others)


def test_accepted_preview_matches_the_full_run(client):
    cfg = _staged_config(stages=dict(structure_variant=2, harmony_variant=1))
    pv = client.post('/api/preview', json=dict(config=cfg, stage='structure')).json()
    hv = client.post('/api/preview', json=dict(config=cfg, stage='harmony')).json()
    full = client.post('/api/generate', json=dict(config=cfg, score=False)).json()
    assert [r['section'] for r in full['plan'] if r['section_start']] == [f"{s['identity']} {s['occurrence']}" for s in pv['sections']]
    assert full['plan'] == pv['plan']
    assert full['curves']['curves'] == pv['curves']['curves']
    assert full['chart'] == hv['chart']
    assert yaml.safe_load(full['resolved'])['stages'] == dict(structure_variant=2, harmony_variant=1)
