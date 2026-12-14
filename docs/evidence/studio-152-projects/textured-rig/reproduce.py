import os,sys,pathlib,subprocess,time
directory=pathlib.Path(__file__).resolve().parent
stage=pathlib.Path(sys.argv[1]).resolve()
out=pathlib.Path(sys.argv[2]).resolve()
out.mkdir()
env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','EGL_PLATFORM':'surfaceless','MESA_SHADER_CACHE_DISABLE':'true','OMP_NUM_THREADS':'2'}
begin=time.perf_counter()
subprocess.run(['/usr/bin/blender','--background','--factory-startup','--disable-autoexec','--threads','2','--python-exit-code','70',
                '--python',str(directory/'render.py'),'--',str(out),str(directory)],env=env,check=True,capture_output=True,timeout=60)
(out/'render-time.txt').write_text(str(time.perf_counter()-begin))
subprocess.run([sys.executable,str(directory/'native_sprite_replay.py'),str(out),str(stage)],check=True,capture_output=True,timeout=60)
