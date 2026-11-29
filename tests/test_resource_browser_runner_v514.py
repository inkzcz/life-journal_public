"""Safety contracts of the real-browser fixture; never starts an external service."""
import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('resource_browser_runner',Path(__file__).with_name('run_resource_browser_v514.py'))
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


def test_unknown_deployment_variables_and_credentials_never_reach_synthetic_api(tmp_path):
    repo=tmp_path/'repo';root=tmp_path/'synthetic'
    env=runner.isolated_env(root,repo,{'PATH':'synthetic-path','HOME':'synthetic-home','DATABASE_URL':'postgresql://synthetic-existing','MEDIA_DIR':'/synthetic-host-media','POSTGRES_PASSWORD':'synthetic-not-real','DATABASE_URL_FILE':'/synthetic-private-config','BACKUP_ROOT':'/synthetic-host-backup','DOCKER_HOST':'tcp://synthetic-host','LJ_FUTURE_DEPLOYMENT_LOCATION':'/synthetic-unsafe-default','PYTHONPATH':'/synthetic-unreviewed-source'})
    assert env['DATABASE_URL']=='sqlite:///'+str(root/'synthetic.db') and env['MEDIA_DIR']==str(root/'media')
    assert env['PYTHONPATH']==str(repo/'backend') and env['HOME']=='synthetic-home'
    for key in ('POSTGRES_PASSWORD','DATABASE_URL_FILE','BACKUP_ROOT','DOCKER_HOST','LJ_FUTURE_DEPLOYMENT_LOCATION'):assert key not in env


def test_existing_port_is_never_reused_or_terminated(tmp_path,monkeypatch):
    class Occupied:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def settimeout(self,*args):pass
        def connect_ex(self,target):assert target==('127.0.0.1',8000);return 0
    monkeypatch.setattr(runner.socket,'socket',lambda:Occupied())
    monkeypatch.setattr(runner.sys,'argv',['runner','--output',str(tmp_path/'new-evidence')])
    called=[];monkeypatch.setattr(runner.subprocess,'run',lambda *a,**kw:called.append(a))
    monkeypatch.setattr(runner.subprocess,'Popen',lambda *a,**kw:called.append(a))
    with pytest.raises(RuntimeError,match='another process'):runner.main()
    assert called==[] and not (tmp_path/'new-evidence').exists()
