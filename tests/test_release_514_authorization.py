"""The new normal-release grant never inherits historical repair privileges."""
import copy
import json
from pathlib import Path
import pytest
from scripts import release_authorization as gate
from scripts import open_source_gate as source


@pytest.fixture
def normal(monkeypatch):
    # Synthetic authorization fixture only; no real PR number or owner evidence
    # is invented. The actual record is bound separately to the real source PR.
    monkeypatch.setitem(gate.RELEASES,'v5.1.14',('licensing/BINARY_RELEASE_v5.1.14_AUTHORIZATION.json',9876))
    return {'format':'life-journal-binary-release-authorization-v1',
        'repository':gate.REPOSITORY,'version':'v5.1.14','source_pull_request':9876,
        'binary_publication_approved':True,'registry_push_approved':False,
        'nas_access_approved':False,'private_repository_changes_approved':False,
        'owner_confirmation_reference':'Synthetic approval fixture, not a real owner authorization',
        'reviewed_main_baseline':'5eca0e2d8c4bd20ac9d20fbabebf44eeef7bb1fe',
        'reviewed_feature_head':'a'*40,'original_license_authorization_unchanged':True,
        'third_party_relicensed':False}


def test_514_normal_authority_has_exact_pr_baseline_and_no_tag_repair(normal):
    assert gate.validate_authorization(normal,'v5.1.14')=='v5.1.14'
    assert gate.validate_authorization(normal,'v5.1.14-candidate.'+'a'*7)=='v5.1.14'


@pytest.mark.parametrize('field,value',[
    ('source_pull_request',9877),('source_pull_request',None),('version','v5.1.12'),
    ('binary_publication_approved',False),('registry_push_approved',True),
    ('nas_access_approved',True),('private_repository_changes_approved',True),
    ('reviewed_main_baseline','b'*40),('reviewed_feature_head','main'),
    ('owner_confirmation_reference',[]),('original_license_authorization_unchanged',False),
    ('third_party_relicensed',True),('unreleased_tag_repair',{}),('retained_tag_identity',{}),
    ('source_binding_supplement',{}),('previous_authorization','historical.json'),
    ('previous_authorization_sha256','0'*64),
])
def test_514_rejects_missing_or_broader_grants(normal,field,value):
    wrong=copy.deepcopy(normal);wrong[field]=value
    with pytest.raises(ValueError):gate.validate_authorization(wrong,'v5.1.14')


def test_514_unknown_future_version_remains_closed(normal):
    with pytest.raises(ValueError):gate.validate_authorization({**normal,'version':'v5.1.15'},'v5.1.15')


def test_514_workflow_scope_keeps_unknown_bytes_and_privileged_actions_closed(normal,tmp_path):
    import hashlib
    raw=b'permissions:\n  contents: write\nrun: gh release create synthetic\n'
    name='.github/workflows/release.yml';workflow=tmp_path/name;workflow.parent.mkdir(parents=True)
    workflow.write_bytes(raw);(tmp_path/'VERSION').write_text('5.1.14\n')
    record=tmp_path/'licensing/BINARY_RELEASE_v5.1.14_AUTHORIZATION.json';record.parent.mkdir()
    normal['technically_reviewed_workflows']={name:{'scope':'v5.1.14-release','sha256':hashlib.sha256(raw).hexdigest()}}
    record.write_text(json.dumps(normal))
    assert source.reviewed_binary_workflows(tmp_path)=={name:'v5.1.14-release'}
    workflow.write_bytes(raw+b'changed')
    assert source.reviewed_binary_workflows(tmp_path)=={}
    for forbidden in (b'pull_request_target',b'permissions: write-all',b'packages: write',
                      b'docker push synthetic',b'gh repo create synthetic',b'run: printenv'):
        assert source.scan_bytes(name,forbidden,binary_workflow_scope='v5.1.14-release')


def test_real_514_authority_is_narrow_and_preserves_the_513_grant():
    root=Path(__file__).resolve().parents[1]
    current=gate.read_authorization(root,'v5.1.14')
    previous=gate.read_authorization(root,'v5.1.13')
    assert current['source_pull_request']==13 and previous['source_pull_request']==12
    assert current['reviewed_main_baseline']=='5eca0e2d8c4bd20ac9d20fbabebf44eeef7bb1fe'
    assert source.reviewed_binary_workflows(root)=={'.github/workflows/ci.yml':'candidate-artifacts','.github/workflows/release.yml':'v5.1.14-release'}
    assert 'unreleased_tag_repair' not in current and 'previous_authorization' not in current
