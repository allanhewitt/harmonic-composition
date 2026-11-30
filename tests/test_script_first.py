"""Script-first flow: the sheet from the server, the sheet and zip with a run, and the one-command runner."""
import importlib
import os
import sys
import zipfile

import pytest
import yaml
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import piece as P

EX = os.path.join(os.path.dirname(__file__), '..', 'pieces', 'examples')
SCRIPT = os.path.join(EX, 'td_d_dorian_slow_evolution.yaml')


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('HC_DATA_DIR', str(tmp_path))
    monkeypatch.delenv('HC_PASSWORD', raising=False)
    import server
    importlib.reload(server)
    return TestClient(server.app)


def config():
    return yaml.safe_load(open(SCRIPT))


def test_api_sheet_returns_the_page(client):
    r = client.post('/api/sheet', json=dict(config=config()))
    assert r.status_code == 200
    html = r.json()['html']
    assert 'Slow evolution in D dorian' in html and 'Bm7b5' in html and 'class="line sound"' in html


def test_api_sheet_gives_a_plain_error_for_a_bad_script(client):
    cfg = config()
    cfg['curve']['levels'] = '[intro] sound 2'
    r = client.post('/api/sheet', json=dict(config=cfg))
    assert r.status_code == 400 and '0 to 1' in r.json()['detail']
    r = client.post('/api/sheet', json=dict(config={}))
    assert r.status_code == 400


def test_generate_keeps_the_sheet_with_the_run(client):
    r = client.post('/api/generate', json=dict(config=config(), score=False))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['files']['sheet'].endswith('_sheet.html')
    page = client.get(f"/runs/{body['run']}/{body['files']['sheet']}")
    assert page.status_code == 200 and 'Slow evolution in D dorian' in page.text


def test_front_end_has_the_sheet_tab_and_written_stages(client):
    html = client.get('/').text
    assert 'data-tab="sheet"' in html and 'id="sheet-frame"' in html and 'sandbox' in html
    js = client.get('/static/app.js').text
    assert "'in the script'" in js and 'api/sheet' in js


def test_runner_writes_sheet_and_zip_in_one_command(tmp_path):
    script = config()
    script['output'] = dict(script['output'], folder=str(tmp_path / 'out'), stem='piece')
    path = tmp_path / 'piece.yaml'
    path.write_text(yaml.safe_dump(script))
    r = P.run(str(path), score=False, sheet=True, zip_midi=True)
    names = sorted(os.path.basename(str(f)) for f in r['files'])
    assert 'piece_sheet.html' in names and 'piece_midi.zip' in names and 'piece_resolved.yaml' in names
    with zipfile.ZipFile(tmp_path / 'out' / 'piece_midi.zip') as z:
        assert any(n.endswith('all_parts.mid') for n in z.namelist())
    assert 'Slow evolution' in (tmp_path / 'out' / 'piece_sheet.html').read_text(encoding='utf-8')


def test_runner_default_is_unchanged(tmp_path):
    script = config()
    script['output'] = dict(script['output'], folder=str(tmp_path / 'out'), stem='piece')
    path = tmp_path / 'piece.yaml'
    path.write_text(yaml.safe_dump(script))
    r = P.run(str(path), score=False)
    names = [os.path.basename(str(f)) for f in r['files']]
    assert not any(n.endswith('_sheet.html') or n.endswith('.zip') for n in names)
