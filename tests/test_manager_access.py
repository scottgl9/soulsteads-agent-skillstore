"""Profile safety and role changes for managed Skillstore dashboards."""
import json
import secrets
from types import SimpleNamespace
from uuid import uuid4

import pytest

from skillstore import managed
from skillstore.server import Handler, add_token, revoke_tokens
from skillstore.store import LocalStore


@pytest.fixture
def profile(tmp_path, monkeypatch):
    path = tmp_path / 'manager-auth.json'
    cfg = dict(manager_origin='https://manager.example.org',
               product_origin='https://registry.example.org', issuer='manager.test',
               team='dev', client_id='registry', client_secret=secrets.token_urlsafe(32),
               principals=[dict(subject=str(uuid4()), account='alex')])
    monkeypatch.setenv('SKILLSTORE_HTTPS_ORIGIN', cfg['product_origin'])
    path.write_text(json.dumps(cfg))
    path.chmod(0o600)
    return path, cfg


def test_restart_blocks_missing_or_readable_secret(profile):
    path, _ = profile
    assert managed.load(path.parent) is not None
    path.chmod(0o644)
    with pytest.raises(ValueError):
        managed.load(path.parent)
    path.unlink()
    with pytest.raises(ValueError):
        managed.load(path.parent)


def test_duplicate_principal_or_local_account_is_rejected(profile):
    path, cfg = profile
    for entry in [dict(subject=str(uuid4()), account='alex'),
                  dict(subject=cfg['principals'][0]['subject'], account='different')]:
        path.write_text(json.dumps(dict(cfg, principals=cfg['principals'] + [entry])))
        with pytest.raises(ValueError):
            managed.load(path.parent)


def test_managed_grants_require_one_live_human(tmp_path):
    handler = SimpleNamespace(store=LocalStore.init(tmp_path / 'registry'))
    root = handler.store.root
    add_token(root, 'alex', kind='agent')
    with pytest.raises(managed.Failure):
        Handler.managed_actor(handler, 'alex')
    add_token(root, 'alex', tracked_operator=True)
    assert Handler.managed_actor(handler, 'alex')['tracked_operator']
    add_token(root, 'alex')
    with pytest.raises(managed.Failure):
        Handler.managed_actor(handler, 'alex')
    revoke_tokens(root, 'alex')
    with pytest.raises(managed.Failure):
        Handler.managed_actor(handler, 'alex')


def test_introspection_requires_pinned_issuer_audience_team_and_expiry(profile, monkeypatch):
    path, cfg = profile
    client = managed.load(path.parent)
    claims = dict(active=True, iss=cfg['issuer'], aud=cfg['client_id'], team=cfg['team'],
                  sub=cfg['principals'][0]['subject'], exp=4102444800)
    monkeypatch.setattr(client, '_post', lambda *args, **kwargs: claims)
    assert str(client._resolve('test')) == claims['sub']
    for field, invalid in dict(active=False, iss='manager.other', aud='another', team='other',
                               sub='invalid', exp=1).items():
        previous, claims[field] = claims[field], invalid
        with pytest.raises(managed.Failure):
            client._resolve('test')
        claims[field] = previous
