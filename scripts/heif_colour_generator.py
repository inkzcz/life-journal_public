"""Build standard RGB ICC profiles locally from H.273 color facts, not private assets."""
import ctypes
import ctypes.util
from pathlib import Path


def nclx_icc(profile):
    from PIL import ImageCms
    if not profile:return None
    primaries=int(profile.get('color_primaries',2));transfer=int(profile.get('transfer_characteristics',2))
    if primaries in (1,2) and transfer in (2,13):return None
    points={1:((.64,.33),(.30,.60),(.15,.06)),12:((.68,.32),(.265,.69),(.15,.06)),9:((.708,.292),(.170,.797),(.131,.046))}
    if primaries not in points or transfer not in (1,2,6,13,14,15):raise ValueError('unsupported NCLX color profile')
    if transfer in (2,13):parameters=(2.4,1/1.055,.055/1.055,1/12.92,.04045,0,0)
    else:
        alpha=1.09929682680944 if transfer in (14,15) else 1.099
        parameters=(1/.45,1/alpha,(alpha-1)/alpha,1/4.5,4.5*(.018053968510807 if transfer in (14,15) else .018),0,0)
    # The active Pillow CMS extension links LittleCMS. POSIX dlsym searches its
    # dependencies; Windows uses the actual installed Pillow dependency DLL.
    import os,PIL
    if os.name=='nt':
        root=Path(PIL.__file__).resolve().parent
        candidates=[*root.glob('*lcms2*.dll'),*(root.parent/'pillow.libs').glob('*lcms2*.dll')]
        if len(candidates)!=1:raise ValueError('color engine unavailable')
        library=ctypes.CDLL(str(candidates[0]))
    else:library=ctypes.CDLL(ImageCms.core.__file__)
    class XyY(ctypes.Structure):_fields_=[('x',ctypes.c_double),('y',ctypes.c_double),('Y',ctypes.c_double)]
    class Triple(ctypes.Structure):_fields_=[('Red',XyY),('Green',XyY),('Blue',XyY)]
    library.cmsBuildParametricToneCurve.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.POINTER(ctypes.c_double)];library.cmsBuildParametricToneCurve.restype=ctypes.c_void_p
    library.cmsCreateRGBProfile.argtypes=[ctypes.POINTER(XyY),ctypes.POINTER(Triple),ctypes.POINTER(ctypes.c_void_p)];library.cmsCreateRGBProfile.restype=ctypes.c_void_p
    library.cmsFreeToneCurve.argtypes=[ctypes.c_void_p];library.cmsCloseProfile.argtypes=[ctypes.c_void_p]
    library.cmsSaveProfileToMem.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32)];library.cmsSaveProfileToMem.restype=ctypes.c_int
    curve=library.cmsBuildParametricToneCurve(None,4,(ctypes.c_double*7)(*parameters))
    if not curve:raise ValueError('invalid transfer curve')
    handle=None
    try:
        rgb=Triple(*(XyY(x,y,1) for x,y in points[primaries]));white=XyY(.3127,.3290,1)
        handle=library.cmsCreateRGBProfile(ctypes.byref(white),ctypes.byref(rgb),(ctypes.c_void_p*3)(curve,curve,curve))
        if not handle:raise ValueError('invalid color profile')
        size=ctypes.c_uint32()
        if not library.cmsSaveProfileToMem(handle,None,ctypes.byref(size)) or not 0<size.value<=1024*1024:raise ValueError('color profile size')
        result=ctypes.create_string_buffer(size.value)
        if not library.cmsSaveProfileToMem(handle,result,ctypes.byref(size)):raise ValueError('color profile encoding')
        return result.raw[:size.value]
    finally:
        if handle:library.cmsCloseProfile(handle)
        library.cmsFreeToneCurve(curve)


def generated_profiles():
    import struct
    result={}
    for primaries in (1,12,9):
        for transfer in (1,13,14):
            raw=nclx_icc({'color_primaries':primaries,'transfer_characteristics':transfer})
            if raw is None:continue
            data=bytearray(raw);data[24:36]=struct.pack('>6H',2000,1,1,0,0,0);data[84:100]=bytes(16)
            result[f'{primaries}:{transfer}']=bytes(data).hex()
    return result


if __name__=='__main__':
    import argparse,importlib.util,json
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    result=generated_profiles()
    if args.check:
        path=Path(__file__).resolve().parents[1]/'backend/app/services/image_colour.py'
        spec=importlib.util.spec_from_file_location('reviewed_image_colour',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        if result!=module.PROFILES:raise SystemExit('Generated ICC profiles differ; review color engine/version')
        print('Standard SDR ICC profiles reproduce exactly')
    else:print(json.dumps(result,sort_keys=True))
