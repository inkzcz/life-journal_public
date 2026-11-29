"""Ask the same native decoder about primary-item transforms; never scan byte substrings."""
import ctypes
import os
from pathlib import Path


def has_container_orientation(data):
    import pillow_heif,_pillow_heif
    if os.name=='nt':
        root=Path(pillow_heif.__file__).resolve().parent
        paths=[*root.glob('*heif*.dll'),*(root.parent/'pillow_heif.libs').glob('*heif*.dll'),*root.parent.glob('libheif-*.dll')]
        if len(paths)!=1:raise ValueError('native orientation provider unavailable')
        lib=ctypes.CDLL(str(paths[0]))
    else:lib=ctypes.CDLL(_pillow_heif.__file__)
    class Error(ctypes.Structure):_fields_=[('code',ctypes.c_int),('subcode',ctypes.c_int),('message',ctypes.c_char_p)]
    pointer=ctypes.c_void_p;uint=ctypes.c_uint32
    lib.heif_context_alloc.argtypes=[];lib.heif_context_alloc.restype=pointer
    lib.heif_context_free.argtypes=[pointer]
    lib.heif_context_read_from_memory_without_copy.argtypes=[pointer,pointer,ctypes.c_size_t,pointer];lib.heif_context_read_from_memory_without_copy.restype=Error
    lib.heif_context_get_primary_image_ID.argtypes=[pointer,ctypes.POINTER(uint)];lib.heif_context_get_primary_image_ID.restype=Error
    lib.heif_item_get_properties_of_type.argtypes=[pointer,uint,ctypes.c_int,ctypes.POINTER(uint),ctypes.c_int];lib.heif_item_get_properties_of_type.restype=ctypes.c_int
    context=lib.heif_context_alloc()
    if not context:raise MemoryError()
    raw=ctypes.create_string_buffer(data)
    try:
        if lib.heif_context_read_from_memory_without_copy(context,raw,len(data),None).code:raise ValueError('invalid HEIF metadata')
        primary=uint()
        if lib.heif_context_get_primary_image_ID(context,ctypes.byref(primary)).code:raise ValueError('missing primary image')
        mirror=lib.heif_item_get_properties_of_type(context,primary.value,int.from_bytes(b'imir','big'),None,0)
        if mirror>0:return True
        count=lib.heif_item_get_properties_of_type(context,primary.value,int.from_bytes(b'irot','big'),None,0)
        if not 0<=count<=32:raise ValueError('orientation property limit')
        values=(uint*count)()
        lib.heif_item_get_properties_of_type(context,primary.value,int.from_bytes(b'irot','big'),values,count)
        lib.heif_item_get_property_transform_rotation_ccw.argtypes=[pointer,uint,uint];lib.heif_item_get_property_transform_rotation_ccw.restype=ctypes.c_int
        return any(lib.heif_item_get_property_transform_rotation_ccw(context,primary.value,value)%360 for value in values)
    finally:lib.heif_context_free(context)
