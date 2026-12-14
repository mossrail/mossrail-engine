"""Optional native runtime for exact pixel repair; NumPy is the portable fallback."""
import ctypes as C
import numpy as np

def repair(a,b,m,library=None,workers=1,scalar=False):
    check=lambda a:isinstance(a,np.ndarray) and a.dtype.str in ('<u4','=u4') and a.ndim==1 and a.flags.c_contiguous
    if not (all(check(q) for q in (a,b,m)) and len(a)==len(b)==len(m)<=16777216 and
            type(workers) is int and 1<=workers<=16):raise ValueError('aligned contiguous u32 lanes and bounded worker count required')
    if library is None:
        out=np.where(m!=0,b,a);return out,out^a,'numpy-cpu'
    lib=C.CDLL(str(library));f=lib.moss_repair_rgba
    ptr=np.ctypeslib.ndpointer(dtype=np.uint32,ndim=1,flags=('C_CONTIGUOUS','ALIGNED'))
    f.argtypes=[ptr]*5+[C.c_size_t,C.c_uint,C.c_bool];f.restype=C.c_int
    out=np.empty_like(a);diff=np.empty_like(a);k=f(a,b,m,out,diff,len(a),workers,scalar)
    if k not in (1,2):raise ValueError("native lane validation failed")
    return out,diff,'avx2' if k==2 else 'scalar'
