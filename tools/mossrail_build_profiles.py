"""Pure build preset planning: only fixed host tools may execute the plan."""
import platform
from mossrail_document import fail

PROFILES={
    'debug':('-O0','-g3','-D_GLIBCXX_ASSERTIONS'),
    'release':('-O2','-DNDEBUG'),
    'development':('-Og','-g','-D_GLIBCXX_ASSERTIONS'),
    'profiling':('-O2','-g','-DNDEBUG','-fno-omit-frame-pointer'),
    'server':('-O2','-DNDEBUG'),
    'headless':('-O2','-DNDEBUG'),
}
ARCH={'x86_64':'x86_64','amd64':'x86_64','aarch64':'aarch64','arm64':'aarch64','i686':'i686','i386':'i686'}
CROSS={'x86_64':'/usr/bin/x86_64-linux-gnu-g++','aarch64':'/usr/bin/aarch64-linux-gnu-g++','i686':'/usr/bin/g++'}

def plan(profile,toolchain='native',arch=None,jobs=1,target='engine'):
    if type(profile) is not str or profile not in PROFILES:
        fail('MR_BUILD_PROFILE','Unknown trusted build profile.')
    if toolchain not in ('native','linux-cross'):
        fail('MR_BUILD_TOOLCHAIN','Unknown trusted build toolchain.')
    if type(jobs) is not int or not 1<=jobs<=4:
        fail('MR_BUILD_JOBS','Parallelism must be an integer from 1 to 4.')
    if target not in ('engine','probe'):
        fail('MR_BUILD_TARGET','Unknown trusted build target.')
    host=ARCH.get(platform.machine().lower())
    if arch is not None and (type(arch) is not str or arch not in ARCH):
        fail('MR_BUILD_ARCH','Architecture must be x86_64, aarch64 or i686.')
    if toolchain=='linux-cross' and arch is None:
        fail('MR_BUILD_ARCH','Cross toolchain requires an explicit target architecture.')
    machine=host if arch is None else ARCH[arch]
    if host not in ('x86_64','aarch64') or toolchain=='native' and machine!=host:
        fail('MR_BUILD_ARCH','Native builds target only the supported host machine.')
    if machine=='i686' and (host!='x86_64' or target!='probe' or toolchain!='linux-cross'):
        fail('MR_BUILD_ARCH','The i686 profile is a freestanding compile-only probe on x86_64.')
    compiler='/usr/bin/g++' if toolchain=='native' else CROSS[machine]
    flags=list(PROFILES[profile])
    if machine=='i686': flags.extend(['-m32','-ffreestanding','-fno-exceptions','-fno-rtti'])
    return {'profile':profile,'toolchain':toolchain,'arch':machine,'jobs':jobs,'compiler':compiler,
            'make_vars':{'CXXFLAGS':' '.join(flags),'LDFLAGS':'-static'},
            'target':target,'artifact':'engine' if target=='engine' else 'compile-i686.o' if machine=='i686' else 'runtime_ecs_test',
            'can_execute_target':machine==host}
