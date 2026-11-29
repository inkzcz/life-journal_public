"""Public snapshot keeps the complete candidate and one business image contract."""
from pathlib import Path
import json
import re

import yaml

ROOT=Path(__file__).resolve().parents[1]


def distribution_root():
    return ROOT/'open_source/template' if (ROOT/'open_source/template').is_dir() else ROOT


def test_four_roles_reuse_one_business_image_and_never_pull_implicitly():
    compose=yaml.safe_load((distribution_root()/'compose.yaml').read_text())
    services=compose['services'];assert set(services)=={'db','api','web','maintenance'}
    assert len({services[r]['image'] for r in ('api','web','maintenance')})==1
    for role in ('api','web','maintenance'):
        assert services[role]['command']==[role]
        assert services[role]['pull_policy']=='never' and not services[role].get('build')
        assert not any('docker.sock' in str(v) for v in services[role].get('volumes',[]))
    assert services['db']['pull_policy']=='never' and 'POSTGRES_IMAGE:?' in services['db']['image']
    assert not any(services[r].get('ports') for r in ('db','api','maintenance'))
    assert services['api']['depends_on']['maintenance']['condition']=='service_healthy'
    assert services['maintenance']['depends_on']['db']['condition']=='service_healthy'
    assert services['web']['depends_on']['api']['condition']=='service_healthy'



def test_product_build_and_runtime_version_constants_are_identical():
    # Check the actual committed source identities, not a browser fixture. A
    # stale frontend VERSION otherwise makes real About/build-info diagnostics
    # report a mismatch even when Vite correctly injected the package version.
    import ast
    expected=(ROOT/'VERSION').read_text().strip()
    assert re.fullmatch(r'\d+\.\d+\.\d+',expected)
    frontend=(ROOT/'frontend/src/version.ts').read_text()
    match=re.fullmatch(r"export const VERSION=['\"]([0-9]+\.[0-9]+\.[0-9]+)['\"];?\s*",frontend)
    assert match,'frontend/src/version.ts must expose its explicit product version'
    identities={'frontend/src/version.ts':match[1],
        'frontend/package.json':json.loads((ROOT/'frontend/package.json').read_text())['version']}
    lock=json.loads((ROOT/'frontend/package-lock.json').read_text())
    identities['frontend/package-lock.json/version']=lock['version']
    identities['frontend/package-lock.json/packages/root']=lock['packages']['']['version']
    for name,variable in [('backend/app/version.py','__version__'),('scripts/release_local.py','TOOL_VERSION')]:
        tree=ast.parse((ROOT/name).read_text())
        assignments=[node for node in tree.body if isinstance(node,ast.Assign)
            and any(isinstance(target,ast.Name) and target.id==variable for target in node.targets)]
        assert len(assignments)==1,name+' must define one explicit version'
        identities[name]=ast.literal_eval(assignments[0].value)
    for name,actual in identities.items():
        assert actual==expected,name+' differs from VERSION'

def test_candidate_features_and_migrations_are_present():
    assert (ROOT/'VERSION').read_text().strip()=='5.1.14'
    for name in ('backend/app/calendar','backend/app/exchange','backend/app/routers/experiences.py',
                 'backend/app/services/experiences.py','backend/app/routers/photo_albums.py',
                 'backend/app/services/photo_stream.py',
                 'backend/alembic/versions/0019_unified_experiences.py',
                 'backend/alembic/versions/0020_photo_albums.py',
                 'backend/alembic/versions/0021_anniversary_calendar.py',
                 'backend/alembic/versions/0022_lodging_cards.py',
                 'backend/alembic/versions/0023_resource_lifecycle.py'):
        assert (ROOT/name).exists(),name
    docker=(ROOT/'Dockerfile').read_text()
    assert re.search(r'FROM python:3\.12-slim-bookworm@sha256:[0-9a-f]{64} AS runtime-base',docker)
    assert 'FROM runtime-base AS business' in docker and 'FROM runtime-base AS python-build' in docker
    assert '--no-binary=psycopg-c' in docker and 'COPY --from=python-build /opt/venv /opt/venv' in docker
    assert 'COPY --from=frontend-build /src/dist /srv' in docker
    assert 'postgresql-17 postgresql-client-17' in docker
    assert 'rm -f /etc/ssl/private/ssl-cert-snakeoil.key' in docker


def test_public_workflow_is_read_only_pinned_and_cannot_publish():
    path=distribution_root()/'.github/workflows/ci.yml'
    data=yaml.safe_load(path.read_text());assert data['permissions']=={'contents':'read'}
    for job in data['jobs'].values():
        for step in job['steps']:
            if 'uses' in step:assert re.fullmatch(r'[^@]+@[0-9a-f]{40}',step['uses'])
            command=step.get('run','')
            assert '\\"' not in command
            assert not any(text in command for text in ('docker push','gh release','gh repo create'))
    text=path.read_text()
    assert 'pull_request_target' not in text
    uploads=[step for job in data['jobs'].values() for step in job['steps']
             if step.get('uses','').startswith('actions/upload-artifact@')]
    assert len(uploads)==2
    upload=next(s for s in uploads if s.get('id')=='delivery-upload')
    visual=next(s for s in uploads if s is not upload)
    assert "github.event_name == 'pull_request'" in visual['if']
    assert visual['with']['retention-days']==7 and visual['with']['compression-level']==9
    visual_paths=visual['with']['path'].splitlines()
    expected_visual={'browser-preview/'+p for p in ('cards-1440-light.png','cards-375-dark.png','cards-custom-theme.png','editor-menu-320.png','editor-time-form-320.png','geometry.json','browser-results.json')}
    expected_visual.update('ai-browser-preview/'+p for p in ('ai-services-1440-light.png','ai-services-320-dark.png','ai-missing-summary-default-320.png','browser-results.json'))
    expected_visual.update('v512-browser-preview/'+p for p in ('v512-1440-light-full.png','v512-320-dark-full.png','browser-results.json'))
    expected_visual.update('v513-'+module+'-browser/browser-results.json' for module in ('article','cards','media','navigation'))
    expected_visual.update({'v513-navigation-browser/19-search-highlight-minimap-1440.png', 'v513-navigation-browser/27-markdown-navigation-1440.png', 'v513-article-browser/01-recording-mode-switch-published-1440.png', 'v513-article-browser/01-create-failure-preserves-draft-1440.png', 'v513-navigation-browser/31-long-travel-50000-200-1440.png', 'v513-article-browser/01-recording-mode-switch-published-390.png', 'v513-navigation-browser/32-navigation-custom-320.png', 'v513-article-browser/01-recording-mode-switch-published-320.png', 'v513-navigation-browser/20-navigation-layout-1440.png', 'v513-navigation-browser/performance.json', 'v513-navigation-browser/23-minimap-drag-1440.png'})
    expected_visual.update(('v513-media-browser/v513-media-1440-info.png', 'v513-media-browser/v513-media-320-dark-shared.png', 'v513-media-browser/v513-media-1440-history.png', 'v513-media-browser/v513-media-320-dark-trash.png', 'v513-media-browser/v513-media-320-dark-failure.png', 'v513-media-browser/v513-media-1440-draft-preserved.png'))
    expected_visual.update('v513-cards-browser/'+p for p in ('02-card-paste-1440.png','04-card-upload-failure-320.png','05-08-image-modes-1440.png','08-hidden-cards-320-dark.png','09-image-defaults-1440.png'))
    expected_visual.update('v513-cards-browser/'+p for p in ('10-lodging-editor-1440.png', '11-lodging-card-1440.png', '12-lodging-card-320.png', '13-same-name-place-choice-1440.png', '14-meal-place-link-1440.png', '15-place-stay-history-1440.png'))
    expected_visual.update('v514-card-save-browser/'+p for p in ('article-bottom-times-1440.png', 'article-bottom-times-320.png', 'article-publish-times-1440.png', 'card-identity-conflict-1440.png', 'card-save-hidden-1440.png', 'card-save-stable-1440.png', 'card-save-stable-320.png', 'card-save-stable-390.png', 'card-save-thumbnail-1440.png', 'browser-results.json'))
    expected_visual.update('v514-confirm-browser/'+p for p in ('confirmation-1440.png', 'confirmation-320.png', 'browser-results.json'))
    expected_visual.update('v514-resource-browser/'+p for p in ('food-branch-aggregation-390.png', 'food-name-aggregation-390.png', 'history-missing-resource-choices-1440.png', 'history-missing-resource-choices-390.png', 'lodging-name-aggregation-1440.png', 'lodging-name-aggregation-390.png', 'resource-history-only-delete-1440.png', 'resource-structural-dependencies-1440.png', 'resource-structural-dependencies-390.png', 'browser-results.json'))
    expected_visual.update('v514-resource-browser/place-branch-form-'+kind+'-'+str(width)+'.png' for kind in ('l','f','h') for width in (1440,390))
    assert len(visual_paths)==75 and set(visual_paths)=={'${{ runner.temp }}/'+p for p in expected_visual}
    assert not any('*' in p or '..' in p for p in visual_paths)
    assert all(p.endswith(('.png','.json')) for p in visual_paths)
    assert "steps.package.outputs.delivery_ready == 'true'" in upload['if']
    assert "github.repository == 'inkzcz/life-journal_public'" in upload['if']
    assert "github.workflow == 'Formal versioned delivery'" in upload['if']
    assert "inputs.release_version == 'v5.1.14'" in upload['if']
    assert upload['with']['retention-days']==1
    paths=upload['with']['path'].splitlines()
    assert len(paths)==10 and all(p.startswith('${{ runner.temp }}/release-assets/') for p in paths)
    assert not any('*' in p or '..' in p for p in paths)
    assert sum(p.endswith('-amd64.tar') for p in paths)==1
    assert upload['with']['include-hidden-files'] is False
    steps=data['jobs']['docker-installation']['steps']
    assert next(i for i,s in enumerate(steps) if 'prepare_distribution.py' in s.get('run',''))<steps.index(upload)
    assert '--require-license' in text and '--redact=100' in text
    assert '--validate-only' in text and 'Released v5.1.13 to v5.1.14' in text


def test_formal_release_is_scoped_to_owner_tag_and_isolates_write_token():
    document=yaml.safe_load((ROOT/'.github/workflows/release.yml').read_text())
    assert document['permissions']=={'contents':'read','actions':'read','pull-requests':'read'}
    jobs=document['jobs']
    assert jobs['build']['needs']=='preflight' and jobs['build']['permissions']=={'contents':'read'}
    assert jobs['build']['with']['release_version']=='${{ needs.preflight.outputs.version }}'
    assert jobs['build']['with']['source_revision']=='${{ needs.preflight.outputs.revision }}'
    assert jobs['build']['with']['annotated_tag_sha']=='${{ needs.preflight.outputs.tag_sha }}'
    publish=jobs['publish']
    assert publish['needs']==['preflight','build'] and publish['permissions']=={'contents':'write','actions':'read'}
    assert "github.ref == 'refs/tags/v5.1.14'" in publish['if']
    assert "github.ref == 'refs/heads/main'" in publish['if'] and "github.event_name == 'workflow_dispatch'" in publish['if']
    assert not any(s.get('uses','').startswith('actions/checkout') for s in publish['steps'])
    for job in jobs.values():
        for step in job.get('steps',[]):
            if 'uses' in step:assert re.fullmatch(r'[^@]+@[0-9a-f]{40}',step['uses'])
    body='\n'.join(s.get('run','') for s in publish['steps'])
    assert 'gh release create "$RELEASE_VERSION" --verify-tag' in body
    assert '--prerelease=false' in body and '--draft=true' in body and '--draft=false' in body
    assert 'gh release download "$RELEASE_VERSION"' in body and 'sha256sum --check' in body
    assert body.index('gh release create')<body.index('gh release download')<body.index('gh release edit')
    assert 'cmp SHA256SUMS.txt' in body and 'same-schema-upgrade.json' in body
    assert not any(s in body for s in ('docker push','--force','--clobber'))


def test_formal_source_uses_verified_tag_worktree_not_orchestration_head():
    document=yaml.safe_load((ROOT/'.github/workflows/ci.yml').read_text())
    steps=document['jobs']['docker-installation']['steps']
    identity=next(s for s in steps if s.get('id')=='identity')['run']
    assert 'git cat-file -t "$ANNOTATED_TAG_SHA"' in identity
    assert 'git worktree add --detach "$app_root" "$SOURCE_REVISION"' in identity
    assert 'python "$app_root/scripts/release_local.py"' in identity
    assert 'git tag' not in identity and 'git push' not in identity
    package=next(s['run'] for s in steps if 'prepare_distribution.py' in s.get('run',''))
    assert '--root "$APP_ROOT" --orchestration-root .' in package


def test_formal_reusable_workflow_runs_full_source_and_browser_regression():
    data=yaml.safe_load((ROOT/'.github/workflows/ci.yml').read_text())
    source=data['jobs']['source-and-tests'];assert 'if' not in source
    text='\n'.join(s.get('run','') for s in source['steps'])
    assert 'Complete exported' not in text or 'pytest' in text
    assert sum('pytest -q tests' in s.get('run','') for s in source['steps'])==2
    assert all(script in text for script in ('browser_article_v513.py','browser_card_images_v513.py','browser_editor_media_v513.py','browser_navigation_v513.py'))
    assert 'browser_writing_preview.py' in text and 'browser_ai_v512.py' in text and 'browser_v512.py' in text and 'playwright==1.64.0' in text
    steps=data['jobs']['docker-installation']['steps']
    upgrade=next(s for s in steps if 'docker_same_schema_upgrade.py' in s.get('run',''))
    assert "env.IMAGE_TAG == 'v5.1.14'" in upgrade['if']
    package=next(s for s in steps if s.get('id')=='package')
    assert '--upgrade' in package['run'] and '--validate-only' in package['run']


def test_native_windows_automation_is_part_of_every_formal_ci():
    data=yaml.safe_load((ROOT/'.github/workflows/ci.yml').read_text())
    job=data['jobs']['windows-toolchain'];assert job['runs-on']=='windows-latest' and 'if' not in job
    text='\n'.join(s.get('run','') for s in job['steps'])
    for name in ('test_windows_launchers.py','test_command_output.py','test_release_source.py','test_unified_images.py'):
        assert name in text
    assert 'docker build' not in text and 'docker push' not in text

def test_intermediary_cleanup_only_follows_public_download_checks():
    jobs=yaml.safe_load((ROOT/'.github/workflows/release.yml').read_text())['jobs']
    public=next(s for s in jobs['publish']['steps'] if s.get('id')=='public-check')
    assert 'hashlib.file_digest(response' in public['run'] and 'actual==sha' in public['run']
    assert 'GH_TOKEN' not in public['run'] and "assert len(expected)==10" in public['run']
    cleanup=jobs['cleanup-current-artifact']
    assert cleanup['needs']==['preflight','build','publish']
    assert cleanup['if']=="needs.publish.outputs.publication_verified == 'true'"
    assert cleanup['permissions']=={'contents':'read','actions':'write'}
    command=cleanup['steps'][-1]['run']
    assert '--artifact-id "$DELIVERY_ARTIFACT_ID"' in command and '--run-id "$GITHUB_RUN_ID"' in command
    assert '--publication-verified "$PUBLICATION_VERIFIED"' in command
    assert 'release delete' not in command


def test_formal_pipeline_rejects_tag_deletion_events_before_any_checkout_or_build():
    workflow=yaml.safe_load((ROOT/'.github/workflows/release.yml').read_text())
    guard=workflow['jobs']['preflight']['if']
    assert "github.repository == 'inkzcz/life-journal_public'" in guard
    assert "(github.event_name != 'push' || github.event.deleted != true)" in guard
    assert workflow['jobs']['build']['needs']=='preflight'
