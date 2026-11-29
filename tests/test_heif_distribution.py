"""Fail closed on native code/source identity; original notices remain immutable."""
import copy
import hashlib
import json
from pathlib import Path
import pytest
from scripts import corresponding_sources as module
ROOT=Path(__file__).resolve().parents[1]


def inventory():
    pins=json.loads((ROOT/'third_party/heif-sources.json').read_text())
    return {'packages':[{'ecosystem':'pypi','name':'pillow-heif','version':'1.9.0'}],
            'heif_native_build':{'format':'life-journal-heif-native-build-v1','components':pins['components'],'libraries':[{'path':'lib/libheif.so.1.23.7','sha256':'a'*64},{'path':'lib/libde265.so.0.1.3','sha256':'b'*64}],'hevc_encoder_included':False,'uncompressed_codec_enabled':False,'plugin_loading_enabled':False},
            'heif_native_libraries':{'opt/heif/lib/libheif.so.1.23.7':'a'*64,'opt/heif/lib/libde265.so.0.1.3':'b'*64}}


def test_actual_native_sources_use_reviewed_upstream_checksums(monkeypatch,tmp_path):
    calls=[]
    def save(url,path,**kwargs):calls.append((url,kwargs));return {'path':str(path),'sha256':kwargs['sha256']}
    monkeypatch.setattr(module,'save_download',save)
    result=module.heif_native_sources(inventory(),tmp_path)
    assert {p['name'] for p in result}=={'libheif','libde265'}
    assert len(calls)==2 and all(len(x[1]['sha256'])==64 for x in calls)


@pytest.mark.parametrize('corruption',['missing-build','changed-source','changed-library','encoder','plugin','uncompressed','empty-libraries'])
def test_native_identity_mismatch_prevents_any_source_download(monkeypatch,tmp_path,corruption):
    data=inventory()
    if corruption=='missing-build':data.pop('heif_native_build')
    elif corruption=='changed-source':data['heif_native_build']['components'][0]['sha256']='c'*64
    elif corruption=='changed-library':data['heif_native_libraries']['opt/heif/lib/libheif.so.1.23.7']='c'*64
    elif corruption=='empty-libraries':data['heif_native_build']['libraries']=[]
    else:data['heif_native_build'][{'encoder':'hevc_encoder_included','plugin':'plugin_loading_enabled','uncompressed':'uncompressed_codec_enabled'}[corruption]]=True
    monkeypatch.setattr(module,'save_download',lambda *a,**k:pytest.fail('Unsafe source receipt must fail before network'))
    with pytest.raises(ValueError):module.heif_native_sources(data,tmp_path)


def test_new_notices_preserve_full_source_legal_bytes_and_old_catalogue():
    old=json.loads((ROOT/'third_party/notice-index.json').read_text())
    assert len(old['files'])==410
    extra=json.loads((ROOT/'third_party/heif-notice-index.json').read_text())
    assert len(extra['files'])==6
    for item in old['files']+extra['files']:
        assert hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest()==item['sha256']
    assert 'BSD' in (ROOT/'third_party/licenses/heif/pillow-heif-LICENSE.txt.txt').read_text() or 'Redistribution and use' in (ROOT/'third_party/licenses/heif/pillow-heif-LICENSE.txt.txt').read_text()
