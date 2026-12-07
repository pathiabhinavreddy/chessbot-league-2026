"""Run paired games through the unmodified official referee; resumable JSONL."""
import argparse, json, os, sys, hashlib
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--kit',required=True);p.add_argument('--bot',required=True);p.add_argument('--label',required=True)
p.add_argument('--output',required=True);p.add_argument('--time',type=float,default=.25)
p.add_argument('--opponents',default='random,greedy,level1,level2,stockfish-skill0,stockfish1320,stockfish1500,stockfish2100,stockfish2800')
p.add_argument('--positions',default='407');a=p.parse_args()
kit=Path(a.kit).resolve();sys.path.insert(0,str(kit))
from core.bot_runner import BotProcess
from core.referee import play_game
paths={'random':kit/'examples/random_bot.py','greedy':kit/'examples/greedy_bot.py',
       'level1':kit/'house_bots/level1.py','level2':kit/'house_bots/level2.py',
       'template':kit/'my_bot/bot.py'}
for name,file in [('stockfish-skill0','stockfish_skill0'),('stockfish1320','stockfish1320'),('stockfish1500','stockfish1500'),('stockfish2100','stockfish2100'),('stockfish2800','stockfish2800')]:paths[name]=kit/'practice'/f'{file}.py'
out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
previous=[json.loads(s) for s in out.read_text().splitlines()] if out.exists() else []
bot_path=Path(a.bot)
if bot_path.is_dir(): bot_path=bot_path/'bot.py'
bot_hash=hashlib.sha256(bot_path.read_bytes()).hexdigest()
if any(r.get('bot_hash') != bot_hash or r.get('budget') != a.time for r in previous):
 raise SystemExit('Output contains a different or unversioned bot/budget. Choose a fresh --output path.')
done={(r['opponent'],r['position'],r['white']) for r in previous}
for opp in a.opponents.split(','):
 for position in map(int,a.positions.split(',')):
  for white in (True,False):
   if (opp,position,white) in done:continue
   me=BotProcess(a.bot,name=a.label);other=BotProcess(paths.get(opp,Path(opp)),name=opp if opp in paths else Path(opp).parent.name)
   r=play_game(me if white else other,other if white else me,position,a.time)
   row={'bot_hash':bot_hash,'bot':a.label,'opponent':opp,'position':position,'white':white,'budget':a.time,'score':r.score_for(white),'result':r.result,'reason':r.reason,'plies':r.plies,'error':r.error,'max_seconds':max(r.think_times.get(a.label,[]) or [0])}
   with out.open('a') as f:f.write(json.dumps(row)+'\n')
   with out.with_suffix('.pgn').open('a') as f:f.write(r.pgn+'\n\n')
   print(json.dumps(row),flush=True)
