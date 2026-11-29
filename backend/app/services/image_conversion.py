"""Bounded local conversion; no HTTP conversion service or persistent HEIC copy."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
from .image_windows_job import assign_decoder_job

MAX_INPUT=10*1024*1024
MAX_OUTPUT=32*1024*1024
MAX_PIXELS=64_000_000
TARGET_PIXELS=20_000_000
_lock=threading.BoundedSemaphore(1)


def heif_content(data):
    if len(data)<16 or data[4:8]!=b'ftyp':return False
    size=int.from_bytes(data[:4],'big')
    if size<16 or size>min(len(data),4096):return False
    brands={data[8:12],*(data[i:i+4] for i in range(16,size,4))}
    return bool(brands&{b'heic',b'heix',b'hevc',b'hevx',b'mif1',b'msf1'}) and not brands&{b'avif',b'avis'}


def convert_local(data):
    if len(data)>MAX_INPUT:raise ValueError('input size limit')
    if not _lock.acquire(timeout=5):raise ValueError('decoder busy')
    try:
        with tempfile.TemporaryFile(mode='w+b') as output:
            proc=subprocess.Popen([sys.executable,'-I',str(Path(__file__).with_name('image_decode_worker.py'))],stdin=subprocess.PIPE,stdout=output,stderr=subprocess.DEVNULL,start_new_session=os.name=='posix')
            close_job=None
            try:
                close_job=assign_decoder_job(proc,768*1024*1024)
                proc.communicate(input=data,timeout=45)
            except BaseException as error:
                if os.name=='posix':
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                else:proc.kill()
                proc.wait(timeout=5)
                if isinstance(error,subprocess.TimeoutExpired):raise ValueError('decoder time limit') from None
                raise
            finally:
                if close_job:close_job()
            if proc.returncode:raise ValueError('bounded image conversion failed (exit '+str(proc.returncode)+')')
            if output.tell()>MAX_OUTPUT:raise ValueError('output size limit')
            output.seek(0);header=output.readline(4097)
            if len(header)>4096 or not header.endswith(b'\n'):raise ValueError('invalid converter response')
            meta=json.loads(header)
            if not isinstance(meta,dict) or not isinstance(meta.get('width'),int) or not isinstance(meta.get('height'),int) or not 0<meta['width']*meta['height']<=TARGET_PIXELS:raise ValueError('invalid dimensions')
            encoded=output.read(MAX_OUTPUT+1)
            if len(encoded)>MAX_OUTPUT or not encoded.startswith(b'\xff\xd8'):raise ValueError('invalid converted image')
            return encoded,meta
    finally:_lock.release()
