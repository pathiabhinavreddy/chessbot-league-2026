"""Build with the official kit and save reproducible validation output."""
import argparse,json,subprocess,sys,hashlib,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--kit',required=True);a=p.parse_args();kit=Path(a.kit).resolve();root=Path(__file__).resolve().parent
with (root/'reports/regressions.txt').open('w') as log:
 subprocess.run([sys.executable,str(root/'test_regressions.py')],stdout=log,stderr=subprocess.STDOUT,check=True)
manifest={}
for name in ['clockwork','challenger']:
 folder=root/name
 with (root/'reports'/f'{name}-validation.txt').open('w') as log:
  subprocess.run([sys.executable,str(kit/'make_submission.py'),str(folder)],cwd=folder,stdout=log,stderr=subprocess.STDOUT,check=True)
 archive=root/f'{name}-candidate.zip';shutil.move(str(folder/'submission.zip'),archive)
 manifest[name]={'bot_sha256':hashlib.sha256((folder/'bot.py').read_bytes()).hexdigest(),'zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'bytes':(folder/'bot.py').stat().st_size}
 print('PACKAGED AND VALIDATED',name,flush=True)
(root/'reports/manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
