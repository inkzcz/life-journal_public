"""Own a disposable loopback API/SQLite fixture for the real Vue browser drill.

Requires the project's Vite development server at 127.0.0.1:5174. Never accepts
production URLs, database credentials or host media paths. Only PNG/JSON browser
results go to --output; random credentials and database files remain private.
"""
import argparse,json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path

BOOTSTRAP=r'''
import json,os,secrets
from pathlib import Path
from app.db import engine,SessionLocal
from app.migrations import upgrade
upgrade(engine)
from app.models import User,AdminUser
from app.security import ph
username='synthetic-v514-'+secrets.token_hex(4);password=secrets.token_urlsafe(30)
with SessionLocal() as db:
    user=User(username=username,password_hash=ph.hash(password));db.add(user);db.flush();db.add(AdminUser(user_id=user.id));db.commit()
root=Path(os.environ['LJ_SYNTHETIC_BROWSER_ROOT']);root.joinpath('media').mkdir()
path=root/'credentials.json';path.write_text(json.dumps({'synthetic_fixture':True,'username':username,'password':password,'origin':'http://127.0.0.1:5174'}));path.chmod(0o600)
'''


ENVIRONMENT_KEYS=frozenset({'PATH','HOME','USER','LOGNAME','LANG','LC_ALL','LC_CTYPE','TMPDIR','TMP','TEMP','SYSTEMROOT','WINDIR','VIRTUAL_ENV','PYTHONUNBUFFERED','XDG_CACHE_HOME','PLAYWRIGHT_BROWSERS_PATH'})


def isolated_env(root,repo,inherited):
    env={key:value for key,value in inherited.items() if key in ENVIRONMENT_KEYS}
    env.update(DATABASE_URL='sqlite:///'+str(root/'synthetic.db'),MEDIA_DIR=str(root/'media'),COOKIE_SECURE='false',PYTHONPATH=str(repo/'backend'),LJ_SYNTHETIC_BROWSER_ROOT=str(root))
    return env


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--chromium',default='/usr/bin/chromium');args=parser.parse_args()
    output=args.output.resolve();repo=Path(__file__).resolve().parents[1]
    if output.exists():raise RuntimeError('Refusing to overwrite an existing browser output directory')
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(('127.0.0.1',8000))==0:raise RuntimeError('Loopback port8000 already belongs to another process; refusing reuse or termination')
    with tempfile.TemporaryDirectory(prefix='lj-v514-real-browser-') as folder:
        root=Path(folder);root.chmod(0o700)
        # Strict allowlist: unknown future deployment/credential variables are
        # absent, rather than relying on an ever-growing denylist.
        env=isolated_env(root,repo,os.environ)
        subprocess.run([sys.executable,'-c',BOOTSTRAP],cwd=repo,env=env,check=True,stdout=subprocess.DEVNULL)
        with (root/'server.log').open('w') as log:
            server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000','--no-access-log'],cwd=repo,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+30
                while True:
                    if server.poll() is not None:raise RuntimeError('Synthetic loopback API exited during startup; exit code '+str(server.returncode))
                    with socket.socket() as probe:
                        probe.settimeout(1)
                        if probe.connect_ex(('127.0.0.1',8000))==0:break
                    if time.monotonic()>=deadline:raise RuntimeError('Synthetic loopback API startup timed out')
                    time.sleep(.2)
                subprocess.run([sys.executable,str(repo/'tests/browser_resource_lifecycle_v514.py'),'--credentials',str(root/'credentials.json'),'--output',str(output),'--chromium',args.chromium],cwd=repo,env=env,check=True)
            finally:
                # Only the exact process object created above; never kill a
                # listener discovered by port or a host/container-wide process.
                if server.poll() is None:
                    server.terminate()
                    try:server.wait(timeout=10)
                    except subprocess.TimeoutExpired:server.kill();server.wait(timeout=10)
        print('Synthetic API stopped; private database/media/credentials removed; browser evidence retained.')
if __name__=='__main__':main()
