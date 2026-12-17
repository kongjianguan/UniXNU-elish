import ctypes as c
import hashlib
from pathlib import Path
import sys

def checked(path,sha,limit):
    if path.resolve()!=path or path.stat().st_size>limit:raise ValueError(path)
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('摘要不一致')
    return data

def verify(reference,source,patch,delta,expected):
    base=checked(Path(reference),source,192<<20)
    compressed=checked(Path(patch),delta,24<<20)
    lib=c.CDLL('libzstd.so.1')
    address,size=c.c_void_p,c.c_size_t
    def function(name,result,*args):
        f=getattr(lib,'ZSTD_'+name)
        f.argtypes=args
        f.restype=result
        return f
    create=function('createDCtx',address)
    release=function('freeDCtx',size,address)
    unpack=function('decompress_usingDict',size,address,address,size,address,size,address,size)
    output=c.create_string_buffer(len(base))
    context=create()
    if not context:raise MemoryError()
    try:
        length=unpack(context,output,len(output),compressed,len(compressed),base,len(base))
        if length!=len(base):raise ValueError('镜像还原长度异常')
    finally:
        if release(context):raise RuntimeError('无法释放解码器')
    result=hashlib.sha256(output).hexdigest()
    if result!=expected:raise ValueError('镜像摘要不一致')
    print(result)

if __name__=='__main__':verify(*sys.argv[1:])
