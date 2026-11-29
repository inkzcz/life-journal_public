"""Build two checksum-pinned upstream libraries; no unreviewed codec/plugin downloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request

COMMON=['-DCMAKE_BUILD_TYPE=Release','-DCMAKE_INSTALL_LIBDIR=lib','-DBUILD_SHARED_LIBS=ON','-DBUILD_TESTING=OFF','-DFETCHCONTENT_FULLY_DISCONNECTED=ON','-DCMAKE_POLICY_VERSION_MINIMUM=3.5']
DE265=['-DENABLE_SDL=OFF','-DENABLE_DECODER=OFF','-DENABLE_ENCODER=OFF','-DENABLE_SHERLOCK265=OFF','-DENABLE_INTERNAL_DEVELOPMENT_TOOLS=OFF','-DWITH_FUZZERS=OFF']
HEIF=['-DWITH_LIBDE265=ON','-DWITH_LIBDE265_PLUGIN=OFF','-DENABLE_PLUGIN_LOADING=OFF','-DWITH_UNCOMPRESSED_CODEC=OFF','-DWITH_LIBSHARPYUV=OFF','-DWITH_LIBSHARPYUV_INTERNAL=OFF','-DWITH_HEADER_COMPRESSION=OFF','-DWITH_EXAMPLES=OFF','-DWITH_GDK_PIXBUF=OFF','-DBUILD_TESTING=OFF','-DBUILD_DOCUMENTATION=OFF','-DBUILD_DEVELOPMENT_TOOLS=OFF','-DENABLE_PARALLEL_TILE_DECODING=OFF']+['-DWITH_'+name+'=OFF' for name in ['X265','KVAZAAR','UVG266','VVDEC','VVENC','X264','OpenH264_DECODER','DAV1D','AOM_DECODER','AOM_ENCODER','SvtEnc','RAV1E','JPEG_DECODER','JPEG_ENCODER','OpenJPEG_ENCODER','OpenJPEG_DECODER','FFMPEG_DECODER','OPENJPH_ENCODER','WEBCODECS']]


def digest(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sources',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--prefix',type=Path,required=True);p.add_argument('--archives',type=Path);p.add_argument('--cmake',default='cmake');p.add_argument('--jobs',type=int,default=2);a=p.parse_args()
    if a.work.exists() or a.prefix.exists() or not 1<=a.jobs<=8:p.error('New build/install directories and bounded jobs required')
    a.work.mkdir(mode=0o700,parents=True);a.prefix.mkdir(mode=0o755,parents=True)
    config=json.loads(a.sources.read_text());records=[]
    env=dict(os.environ);env['PKG_CONFIG_PATH']=str(a.prefix/'lib/pkgconfig');env['CMAKE_PREFIX_PATH']=str(a.prefix)
    for component in config['components']:
        archive=a.work/component['archive']
        if a.archives:shutil.copyfile(a.archives/component['archive'],archive)
        else:
            with urllib.request.urlopen(component['url'],timeout=120) as response,archive.open('xb') as out:
                size=0
                while data:=response.read(1024*1024):
                    size+=len(data)
                    if size>64*1024*1024:raise ValueError('Native source size limit')
                    out.write(data)
        if digest(archive)!=component['sha256']:raise ValueError('Upstream native source checksum mismatch')
        source=a.work/(component['name']+'-'+component['version'])
        with tarfile.open(archive) as tar:tar.extractall(a.work,filter='data')
        if not source.is_dir() or source.is_symlink():raise ValueError('Invalid source root')
        flags=COMMON+['-DCMAKE_INSTALL_PREFIX='+str(a.prefix)]+(DE265 if component['name']=='libde265' else HEIF)
        build=a.work/(component['name']+'-build')
        subprocess.run([a.cmake,'-S',str(source),'-B',str(build),*flags],check=True,env=env)
        cache={}
        for line in (build/'CMakeCache.txt').read_text().splitlines():
            if line and not line.startswith(('#','//')) and '=' in line:
                key,value=line.split('=',1);cache[key.split(':',1)[0]]=value
        expected=DE265 if component['name']=='libde265' else HEIF
        verified={}
        for flag in expected:
            key,value=flag[2:].split('=',1)
            if cache.get(key)!=value:raise ValueError('Native feature configuration mismatch: '+key)
            verified[key]=value
        subprocess.run([a.cmake,'--build',str(build),'--parallel',str(a.jobs)],check=True,env=env)
        subprocess.run([a.cmake,'--install',str(build)],check=True,env=env)
        legal=a.prefix/'share/licenses'/component['name'];legal.mkdir(parents=True)
        for name in component['legal_paths']:
            path=source/name
            if not path.is_file() or path.is_symlink():raise ValueError('Missing native copyright/grant')
            shutil.copyfile(path,legal/name.replace('/','-'))
        records.append({**component,'cmake_flags':flags,'verified_cache':verified,'patches':[]})
    result={'format':'life-journal-heif-native-build-v1','components':records,'compiler':subprocess.check_output(['c++','--version'],text=True).splitlines()[0],'cmake':subprocess.check_output([a.cmake,'--version'],text=True).splitlines()[0],'libraries':[{'path':str(p.relative_to(a.prefix)),'sha256':digest(p)} for p in sorted((a.prefix/'lib').glob('*.so*')) if p.is_file() and not p.is_symlink()],'hevc_encoder_included':False,'uncompressed_codec_enabled':False,'plugin_loading_enabled':False}
    (a.prefix/'heif-build.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
