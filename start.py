"""Create a private project environment once, then run the local dashboard."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv

base=Path(__file__).resolve().parent
os.chdir(base)
env=base/'.venv'
python=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
requirements=base/'requirements.txt'
stamp=env/'jalrakshak-release'
fingerprint=hashlib.sha256(requirements.read_bytes()).hexdigest()
def run():
    if not python.exists():
        if sys.version_info<(3,11):raise SystemExit('Please install Python 3.12 or 3.11 and reopen Start.bat.')
        print('Creating a local Python environment for JalRakshak...',flush=True)
        venv.create(env,with_pip=True)
    if not stamp.exists() or stamp.read_text()!=fingerprint:
        print('Installing dependencies. Internet access is required for the first launch.',flush=True)
        subprocess.run([str(python),'-m','pip','install','-r',str(requirements)],check=True)
        stamp.write_text(fingerprint)
    raise SystemExit(subprocess.call([str(python),'-B',str(base/'day15.py'),'--open']))
if __name__=='__main__':
    try:run()
    except KeyboardInterrupt:raise SystemExit(0)
    except (OSError,subprocess.CalledProcessError) as error:
        print('Could not start the dashboard. Check your connection and read README.md for manual installation.')
        raise SystemExit(str(error))
