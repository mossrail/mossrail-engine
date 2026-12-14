"""Canonical USTAR gzip and detached Ed25519 manifest; verification never extracts."""
import gzip,json,os,re,subprocess,tarfile,zlib
from io import BytesIO
from hashlib import sha256
from mossrail_document import Fault

MAX_FILES=256
MAX_DATA=48*1024*1024
MAX_ARCHIVE=MAX_DATA+1024*1024
MANIFEST='MOSSRAIL-MANIFEST.json'
SIGNATURE='MOSSRAIL-MANIFEST.ed25519'
SCHEMA='mossrail.build-package/v1'
SPKI_ED25519=bytes.fromhex('302a300506032b6570032100')
VERSION=re.compile(r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:-[a-zA-Z0-9.-]{1,40})?\Z')

def _need(ok,code='FORMAT'):
    if not ok: raise Fault('MR_BUILD_PACKAGE_'+code,'Invalid or unsupported signed build package.')

def _clean(name):
    return (type(name) is str and len(name)<=100 and
            all(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}',p) and not p.endswith('.') for p in name.split('/')))

def _files(files,modes):
    _need(type(files) is dict and 1<=len(files)<=MAX_FILES and set(modes)==set(files))
    folded={MANIFEST.lower(),SIGNATURE.lower()}
    dirs=set()
    total=0
    for name,data in files.items():
        _need(_clean(name) and type(data) is bytes and modes[name] in (0o644,0o755))
        k=name.lower();_need(k not in folded);folded.add(k)
        split=k.split('/');dirs.update('/'.join(split[:i]) for i in range(1,len(split)))
        total+=len(data);_need(total<=MAX_DATA,'LIMIT')
    _need(not dirs.intersection(folded))

def _manifest(files,modes,version):
    _need(type(version) is str and VERSION.fullmatch(version),'VERSION')
    return {'schema':SCHEMA,'version':version,'files':[{'path':k,'bytes':len(v),'sha256':sha256(v).hexdigest(),
             'mode':modes[k]} for k,v in sorted(files.items())]}

def _wire(doc):
    return json.dumps(doc,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('ascii')+b'\n'

def _openssl(args,inputs):
    fds=[]
    try:
        for value in inputs:
            fd=os.memfd_create('mossrail-build',os.MFD_CLOEXEC);fds.append(fd)
            with os.fdopen(os.dup(fd),'wb') as stream: stream.write(value)
            os.lseek(fd,0,os.SEEK_SET)
        paths=[f'/proc/self/fd/{fd}' for fd in fds]
        p=subprocess.run(['/usr/bin/openssl',*[arg.format(*paths) for arg in args]],
                         pass_fds=fds,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,env={'LANG':'C','PATH':'/usr/bin:/bin'},timeout=5)
        return p.returncode,p.stdout
    except (OSError,AttributeError,subprocess.TimeoutExpired):
        raise Fault('MR_BUILD_PACKAGE_CRYPTO','OpenSSL or Linux memfd unavailable.') from None
    finally:
        for fd in fds: os.close(fd)

def _key(pem,public):
    _need(type(pem) is bytes and 0<len(pem)<=4096,'KEY')
    flags=['-pubin'] if public else ['-passin','pass:']
    rc,der=_openssl(['pkey','-in','{0}',*flags,'-pubout','-outform','DER'],[pem])
    _need(rc==0 and der.startswith(SPKI_ED25519) and len(der)==len(SPKI_ED25519)+32,'KEY')

def _tar(files,modes,manifest,signature):
    out=BytesIO()
    with tarfile.open(fileobj=out,mode='w:',format=tarfile.USTAR_FORMAT) as archive:
        for name,payload in sorted({**files,MANIFEST:manifest,SIGNATURE:signature}.items()):
            item=tarfile.TarInfo(name);item.size,item.mode=len(payload),modes.get(name,0o644)
            archive.addfile(item,BytesIO(payload))
    return out.getvalue()

def build(files,private_key_pem,*,version='1.0.0',executables=()):
    _need(type(files) is dict and type(executables) in (tuple,list) and all(type(x) is str and x in files for x in executables))
    modes=dict.fromkeys(files,0o644);modes.update({k:0o755 for k in executables})
    _files(files,modes);_key(private_key_pem,False)
    declaration=_wire(_manifest(files,modes,version))
    rc,sig=_openssl(['pkeyutl','-sign','-rawin','-inkey','{0}','-passin','pass:','-in','{1}'],[private_key_pem,declaration])
    _need(rc==0 and len(sig)==64,'SIGNATURE')
    return gzip.compress(_tar(files,modes,declaration,sig),compresslevel=9,mtime=0)

def verify(blob,trusted_public_key_pem):
    _need(type(blob) is bytes and 0<len(blob)<=MAX_ARCHIVE,'LIMIT');_key(trusted_public_key_pem,True)
    try:
        decoder=zlib.decompressobj(wbits=31);raw=decoder.decompress(blob,MAX_ARCHIVE+1)
        _need(len(raw)<=MAX_ARCHIVE and decoder.eof and not decoder.unused_data,'LIMIT')
        files={};modes={}
        with tarfile.open(fileobj=BytesIO(raw),mode='r:') as archive:
            for entry in archive:
                _need(entry.type==tarfile.REGTYPE and _clean(entry.name) and entry.name not in files
                      and len(files)<MAX_FILES+2 and 0<=entry.size<=MAX_DATA)
                ref=archive.extractfile(entry);_need(ref is not None)
                with ref: files[entry.name]=ref.read()
                modes[entry.name]=entry.mode
    except (tarfile.TarError,zlib.error,OSError,ValueError,EOFError):
        raise Fault('MR_BUILD_PACKAGE_FORMAT','Malformed tar or gzip.') from None
    declaration=files.pop(MANIFEST,b'');sig=files.pop(SIGNATURE,b'')
    modes.pop(MANIFEST,None);modes.pop(SIGNATURE,None)
    try:
        old=json.loads(declaration)
        _need(type(old) is dict,'MANIFEST')
    except (ValueError,RecursionError):
        raise Fault('MR_BUILD_PACKAGE_MANIFEST','Malformed manifest.') from None
    _files(files,modes);doc=_manifest(files,modes,old.get('version'))
    _need(declaration==_wire(doc) and len(sig)==64,'MANIFEST')
    _need(raw==_tar(files,modes,declaration,sig))
    rc,_=_openssl(['pkeyutl','-verify','-rawin','-pubin','-inkey','{0}','-in','{1}','-sigfile','{2}'],[trusted_public_key_pem,declaration,sig])
    _need(rc==0,'SIGNATURE')
    return doc
