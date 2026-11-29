"""Windows-only bounded child job; no platform-wide policy or process mutation."""
import os


def assign_decoder_job(process,memory_bytes):
    if os.name!='nt':return None
    import ctypes
    from ctypes import wintypes as w
    size=ctypes.c_size_t
    class Basic(ctypes.Structure):
        _fields_=[('process_time',ctypes.c_longlong),('job_time',ctypes.c_longlong),('flags',w.DWORD),('min_working',size),('max_working',size),('active',w.DWORD),('affinity',size),('priority',w.DWORD),('scheduling',w.DWORD)]
    class Io(ctypes.Structure):_fields_=[(name,ctypes.c_ulonglong) for name in ('read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]
    class Extended(ctypes.Structure):_fields_=[('basic',Basic),('io',Io),('process_memory',size),('job_memory',size),('peak_process',size),('peak_job',size)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR];kernel.CreateJobObjectW.restype=w.HANDLE
    kernel.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD];kernel.SetInformationJobObject.restype=w.BOOL
    kernel.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];kernel.AssignProcessToJobObject.restype=w.BOOL
    kernel.CloseHandle.argtypes=[w.HANDLE];kernel.CloseHandle.restype=w.BOOL
    handle=kernel.CreateJobObjectW(None,None)
    if not handle:raise OSError('decoder resource job unavailable')
    try:
        info=Extended();info.basic.flags=0x100|0x2000|0x8|0x2;info.basic.process_time=25*10_000_000;info.basic.active=1;info.process_memory=memory_bytes
        if not kernel.SetInformationJobObject(handle,9,ctypes.byref(info),ctypes.sizeof(info)) or not kernel.AssignProcessToJobObject(handle,w.HANDLE(int(process._handle))):raise OSError('decoder resource limits unavailable')
    except BaseException:kernel.CloseHandle(handle);raise
    return lambda:kernel.CloseHandle(handle)
