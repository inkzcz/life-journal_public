"""Real source modifications in a disposable CI container; never alter its image."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from build_heif_native import COMMON,DE265,HEIF
from command_errors import summarize


def command(args,**kwargs):
    result=subprocess.run(args,capture_output=True,text=True,timeout=600,**kwargs)
    if result.returncode:raise RuntimeError('HEIF replacement failed: '+args[0]+'; exit='+str(result.returncode)+'; '+summarize(result.stderr or result.stdout))
    return result


def main():
    if os.getenv('RUN_LJ_HEIF_RELINK')!='1' or os.getuid()!=0:raise RuntimeError('Explicit disposable source-only test required')
    config=json.loads(Path('/input/heif-sources.json').read_text())
    command(['apt-get','update']);command(['apt-get','install','-y','--no-install-recommends','g++','make','cmake','pkg-config'])
    work=Path('/tmp/heif-relink');work.mkdir();prefix=work/'replacement';prefix.mkdir()
    env=dict(os.environ,PKG_CONFIG_PATH=str(prefix/'lib/pkgconfig'),CMAKE_PREFIX_PATH=str(prefix))
    replacements=[]
    for component in config['components']:
        archive=Path('/input')/component['archive']
        if hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()!=component['sha256']:raise ValueError('Replacement source integrity mismatch')
        with tarfile.open(archive) as tar:
            if sum(m.size for m in tar.getmembers())>256*1024*1024:raise ValueError('Source expansion limit')
            tar.extractall(work,filter='data')
        root=work/(component['name']+'-'+component['version'])
        relative,original=('libde265/de265.cc','return (LIBDE265_VERSION);') if component['name']=='libde265' else ('libheif/api/libheif/heif_library.cc','return (LIBHEIF_VERSION);')
        path=root/relative;text=path.read_text()
        if text.count(original)!=1:raise ValueError('Reviewed replacement function changed')
        modified='return "'+component['version']+'-lj-replacement";'
        path.write_text(text.replace(original,modified))
        flags=COMMON+['-DCMAKE_INSTALL_PREFIX='+str(prefix)]+(DE265 if component['name']=='libde265' else HEIF)
        build=work/(component['name']+'-build')
        command(['cmake','-S',str(root),'-B',str(build),*flags],env=env)
        command(['cmake','--build',str(build),'--parallel','2'],env=env)
        command(['cmake','--install',str(build)],env=env)
        replacements.append({'name':component['name'],'source_sha256':component['sha256'],'modified_path':relative,'replacement':modified})
    probe='''
import ctypes,io,json,subprocess
import _pillow_heif,pillow_heif
from pathlib import Path
from app.services.image_upload import prepare_image
assert __import__('os').getuid()==10001
info=pillow_heif.libheif_info()
assert info['libheif']=='1.23.7-lj-replacement'
assert '1.1.3-lj-replacement' in info['decoders']['libde265']
link=subprocess.check_output(['ldd',_pillow_heif.__file__],text=True)
assert '/tmp/heif-relink/replacement/lib/libheif.so' in link and '/tmp/heif-relink/replacement/lib/libde265.so' in link
assert 'x265' not in link and 'not found' not in link
files,meta=prepare_image(Path('/input/synthetic.heic').read_bytes(),'synthetic.heic')
assert meta['mime_type']=='image/jpeg' and (meta['width'],meta['height'])==(48,64)
assert files['original'].startswith(b'\\xff\\xd8')
print(json.dumps({'modified_libraries_loaded':True,'pillow_heif_api_compatible':True,'actual_decode_and_orientation':'passed','decoder':info,'uid':__import__('os').getuid()}))
'''
    result=command([sys.executable,'-c',probe],env=dict(os.environ,LD_LIBRARY_PATH=str(prefix/'lib')),user=10001,group=10001)
    report=json.loads(result.stdout);report['replacement_sources']=replacements
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':main()
