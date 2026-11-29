"""Source-bound local Docker HEIF LGPL replacement drill; no image publication."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import local_images
from scripts.test_pillow_relink import validate_relink_image
from scripts.command_errors import summarize


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--image-tag',required=True);parser.add_argument('--sources',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.exists() or args.output.is_symlink():parser.error('New receipt required')
    commands=local_images.Docker();local_images.local_context(commands)
    validate_relink_image(args.image_tag,local_images.inspect(commands,'life-journal:'+args.image_tag))
    root=Path(__file__).resolve().parents[1];private=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    pins=json.loads((root/'third_party/heif-sources.json').read_text());sources=json.loads((args.sources/'sources.json').read_text())
    mounts=[]
    for component in pins['components']:
        receipt=next(p for p in sources['records'] if p.get('ecosystem')=='heif-native' and p['name']==component['name'] and p['version']==component['version'])
        if len(receipt['files'])!=1:raise ValueError('Unexpected native source layout')
        item=receipt['files'][0];path=(args.sources/item['path']).absolute()
        if path.is_symlink() or any(p.is_symlink() for p in path.parents) or private not in path.resolve().parents or not path.is_file() or hashlib.file_digest(path.open('rb'),'sha256').hexdigest()!=component['sha256'] or item['sha256']!=component['sha256']:raise ValueError('Runner-private exact native source required')
        mounts.extend(['--mount','type=bind,src='+str(path)+',dst=/input/'+component['archive']+',readonly'])
    sys.path.insert(0,str(root/'tests'))
    from heif_samples import heif_sample
    fixture=private/('heif-relink-'+secrets.token_hex(6)+'.heic');fixture.write_bytes(heif_sample(orientation=6))
    for source,dest in [(root/'third_party/heif-sources.json','/input/heif-sources.json'),(root/'tests/heif_relink_probe.py','/probe.py'),(root/'scripts/build_heif_native.py','/build_heif_native.py'),(root/'scripts/command_errors.py','/command_errors.py'),(fixture,'/input/synthetic.heic')]:
        mounts.extend(['--mount','type=bind,src='+str(source)+',dst='+dest+',readonly'])
    name='lj-lgpl-heif-'+secrets.token_hex(6)
    existing=subprocess.run(['docker','ps','-a','--filter','name=^/'+name+'$','--format','{{.ID}}'],check=True,capture_output=True,text=True)
    if existing.stdout.strip():raise ValueError('Test container conflict')
    cmd=['docker','run','--rm','--pull=never','--platform','linux/amd64','--name',name,'--label','io.life-journal.heif-drill='+name,'--cpus','2','--memory','2g',*mounts,'-e','RUN_LJ_HEIF_RELINK=1','--entrypoint','python','life-journal:'+args.image_tag,'/probe.py']
    try:
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=1500)
        if result.returncode:raise RuntimeError('HEIF replacement failed; exit='+str(result.returncode)+'; '+summarize(result.stderr))
        report=json.loads(result.stdout.strip().splitlines()[-1])
        remaining=subprocess.run(['docker','ps','-a','--filter','name=^/'+name+'$','--format','{{.ID}}'],check=True,capture_output=True,text=True)
        if remaining.stdout.strip():raise RuntimeError('HEIF replacement cleanup incomplete')
        report['image_tag']=args.image_tag;args.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
    except BaseException:
        owner=subprocess.run(['docker','inspect',name,'--format','{{index .Config.Labels "io.life-journal.heif-drill"}}'],capture_output=True,text=True)
        if owner.returncode==0 and owner.stdout.strip()==name:subprocess.run(['docker','stop','--time','10',name],capture_output=True,text=True)
        raise
    finally:fixture.unlink(missing_ok=True)


if __name__=='__main__':main()
