"""Sequential benchmark driver: no training/parallel matches during timing tests."""
import argparse,subprocess,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--kit',required=True);p.add_argument('--baseline-dir',required=True);p.add_argument('--output-dir');a=p.parse_args()
root=Path(__file__).resolve().parent;kit=Path(a.kit).resolve();base=Path(a.baseline_dir).resolve()
out_dir=Path(a.output_dir).resolve() if a.output_dir else root/'runs'/time.strftime('%Y%m%d-%H%M%S')
all_opponents='template,random,greedy,level1,level2,stockfish-skill0,stockfish1320,stockfish1500,stockfish2100,stockfish2800'
jobs=[('clockwork-candidate',root/'clockwork/bot.py',all_opponents,'407'),
      ('challenger-candidate',root/'challenger/bot.py',all_opponents,'407'),
      ('clockwork-original',base/'clockwork.py',all_opponents,'407'),
      ('challenger-original',base/'challenger.py',all_opponents,'407'),
      ('clockwork-candidate-headtohead',root/'clockwork/bot.py',str(base/'clockwork.py'),'121,327'),
      ('challenger-candidate-headtohead',root/'challenger/bot.py',str(base/'challenger.py'),'121,327'),
      ('candidate-headtohead',root/'clockwork/bot.py',str(root/'challenger/bot.py'),'121,327')]
for name,bot,opponents,positions in jobs:
 print('START',name,flush=True)
 subprocess.run([sys.executable,str(root/'benchmark.py'),'--kit',str(kit),'--bot',str(bot),'--label',name,'--output',str(out_dir/f'{name}.jsonl'),'--opponents',opponents,'--positions',positions],check=True)
print('ALL BENCHMARK JOBS COMPLETE',flush=True)
