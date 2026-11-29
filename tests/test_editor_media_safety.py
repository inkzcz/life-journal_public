"""Inline management uses the existing conservative media lifecycle, synthetic only."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from test_api import SessionLocal, csrf, engine, login, reset_limiter
from test_archive import upload
from test_content import client, make_type, record_payload, update_payload, write
from app.archive_models import MediaAsset, MediaPurgeOperation
from app.content_models import ContentRecord
from app.services.experiences import serialize,entries

A = '/api/admin/archive'


def remove(c, asset, revision=None):
    return c.request('DELETE', A + '/media/' + asset['id'], headers=csrf(c),
                     json={'expected_revision': asset['revision'] if revision is None else revision})


def card(kind, media_id):
    fields = {'image_display': 'hidden', 'description': '合成备注\n第二行', 'preserved_unknown': '保留扩展'}
    return {'id': str(uuid.uuid4()), 'kind': kind, 'name': '合成卡片-'+uuid.uuid4().hex[:10],
            'fields': fields, 'media_ids': [media_id]}


def create(c, t, body):
    response = write(c, '/records', (record_payload(t) | {'body': body, 'body_format': 2, 'status': 'draft'}))
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize('kind', list('lfmsgth'))
def test_hidden_card_media_remains_protected_in_current_history_and_trash(client, kind):
    media = upload(client).json()
    t = make_type(client)
    entry = card(kind, media['id'])
    original = create(client, t, '前文\n\n' + serialize(entry) + '\n\n后文')
    before = original['body']
    bound=entries(before)[0]
    assert bound['id']==entry['id'] and bound['media_ids']==entry['media_ids']
    assert all(bound['fields'].get(k)==v for k,v in entry['fields'].items())
    entry=bound
    detail = client.get(A + '/media/' + media['id']).json()
    assert detail['usage_counts']['current'] == 1
    assert detail['usage_counts']['history'] >= 1
    assert any(r['kind'] == '卡片图片' and r['category'] == 'current' for r in detail['usages'])
    assert remove(client, media).status_code == 409
    assert client.get('/api/admin/content/records/' + original['id']).json()['body'] == before

    # Removing the current reference never erases immutable history protection.
    updated = write(client, '/records/' + original['id'],
                    update_payload(original, body='前文\n\n后文', body_format=2), 'put')
    assert updated.status_code == 200, updated.text
    assert remove(client, media).status_code == 409
    detail = client.get(A + '/media/' + media['id']).json()
    assert detail['usage_counts']['history'] >= 1
    assert client.get('/api/library-media/' + media['id'] + '/original').status_code == 200

    # A second active source and a soft-deleted source also retain full protection.
    other = create(client, t, serialize(entry))
    assert write(client, '/records/' + other['id'], {'expected_revision': other['revision']}, 'delete').status_code == 200
    detail = client.get(A + '/media/' + media['id']).json()
    assert detail['usage_counts']['trash'] == 1
    assert remove(client, media).status_code == 409


def test_unique_unsaved_media_soft_delete_retains_original_and_can_compensate(client):
    media = upload(client).json()
    original = client.get('/api/library-media/' + media['id'] + '/original').content
    assert client.get(A + '/media/' + media['id']).json()['usages'] == []
    assert remove(client, media).status_code == 200
    assert remove(client, media).status_code == 404  # No false repeated-success claim.
    folder = client.app.state.settings.media_dir / 'library-v1' / media['id']
    assert (folder / 'original').read_bytes() == original
    trashed = client.get(A + '/media-trash/' + media['id']).json()
    restored = client.post(A + '/media-trash/actions', headers=csrf(client), json={
        'action': 'restore', 'request_key': str(uuid.uuid4()), 'confirmation': '恢复图片',
        'confirm_count': 1, 'items': [{'id': media['id'], 'expected_revision': trashed['revision']}]})
    assert restored.status_code == 200
    assert restored.json()['items'][0]['state'] == 'restored'
    assert client.get('/api/library-media/' + media['id'] + '/original').content == original


def test_stale_media_preview_cannot_override_revision_or_new_saved_reference(client):
    media = upload(client).json()
    stale = dict(media)
    changed = client.put(A + '/media/' + media['id'], headers=csrf(client),
                         json={'expected_revision': media['revision'], 'title': '合成新版本'})
    assert changed.status_code == 200
    assert remove(client, stale).status_code == 409
    t = make_type(client)
    created = create(client, t, serialize(card('m', media['id'])))
    assert remove(client, changed.json()).status_code == 409
    assert client.get('/api/admin/content/records/' + created['id']).json()['body'] == created['body']


def test_soft_delete_database_commit_failure_preserves_database_and_all_files(client, monkeypatch):
    media = upload(client).json()
    root = client.app.state.settings.media_dir / 'library-v1' / media['id']
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    original_commit = Session.commit

    def fail_only_media_delete(db):
        if any(isinstance(row, MediaAsset) and row.id == media['id'] and row.deleted_at is not None for row in db.dirty):
            raise RuntimeError('synthetic soft-delete commit failure')
        return original_commit(db)

    with monkeypatch.context() as scoped:
        scoped.setattr(Session, 'commit', fail_only_media_delete)
        with pytest.raises(RuntimeError, match='synthetic soft-delete'):
            remove(client, media)
    assert client.get(A + '/media/' + media['id']).status_code == 200
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before
    with SessionLocal() as db:
        assert db.get(MediaAsset, media['id']).deleted_at is None


def test_final_delete_still_requires_admin_csrf_and_a_valid_media_identity(client):
    media = upload(client).json()
    assert client.request('DELETE', A + '/media/' + media['id'], json={'expected_revision': media['revision']}).status_code == 403
    assert client.request('DELETE', A + '/media/not-a-uuid', headers=csrf(client), json={'expected_revision': 1}).status_code == 422
    with TestClient(client.app, base_url='https://testserver') as anonymous:
        assert anonymous.request('DELETE', A + '/media/' + media['id'], headers=csrf(anonymous), json={'expected_revision': 1}).status_code == 401
    assert client.get(A + '/media/' + media['id']).status_code == 200


def test_physical_file_failure_is_reported_as_incomplete_and_can_resume(client, monkeypatch):
    from pathlib import Path
    media = upload(client).json()
    assert remove(client, media).status_code == 200
    trashed = client.get(A + '/media-trash/' + media['id']).json()
    original_unlink = Path.unlink

    def fail_original(path, *args, **kwargs):
        if path.name == 'original' and media['id'] in path.parts:
            raise OSError('synthetic unlink failure')
        return original_unlink(path, *args, **kwargs)

    payload = {'action': 'purge', 'request_key': str(uuid.uuid4()), 'confirmation': '永久删除图片',
               'confirm_count': 1, 'items': [{'id': media['id'], 'expected_revision': trashed['revision']}]}
    with monkeypatch.context() as scoped:
        scoped.setattr(Path, 'unlink', fail_original)
        response = client.post(A + '/media-trash/actions', headers=csrf(client), json=payload)
    assert response.status_code == 200
    result = response.json()['items'][0]
    assert result['state'] == 'db_committed' and result['state'] != 'completed'
    operation_id = result['operation_id']
    with SessionLocal() as db:
        op = db.get(MediaPurgeOperation, operation_id)
        assert op.state == 'db_committed' and op.error_code == 'operation_interrupted'
    resumed = client.post(A + '/media-purge-operations/' + operation_id, headers=csrf(client),
                          json={'action': 'retry', 'confirmation': '继续永久删除'})
    assert resumed.status_code == 200 and resumed.json()['state'] == 'completed'


def test_concurrent_hidden_card_reference_and_soft_delete_are_serialized(client):
    # Both SQLite BEGIN IMMEDIATE and PG advisory write locks must protect the
    # real source write against an actual final media deletion, not a UI preview.
    media = upload(client).json()
    t = make_type(client)
    record = create(client, t, '合成原文')

    def attempt(mode):
        with TestClient(client.app, base_url='https://testserver') as other:
            login(other)
            if mode == 'attach':
                return write(other, '/records/' + record['id'], update_payload(record,
                             body=serialize(card('g', media['id'])), body_format=2), 'put').status_code
            return remove(other, media).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, ['attach', 'delete']))
    # Structured body validation deliberately reports removed media as 422.
    assert results in ([200, 409], [422, 200]), results
    with SessionLocal() as db:
        m, r = db.get(MediaAsset, media['id']), db.get(ContentRecord, record['id'])
        assert not (m.deleted_at and media['id'] in r.body)
