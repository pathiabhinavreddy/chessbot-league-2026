"""Offline on-policy TD(0) self-play for three handcrafted evaluation weights.
No neural network, external engine, opening book or outside game dataset.
Only the exported bot.py runs in the arena. Training is a separate local task.
"""
import argparse, importlib.util, json, math, random, re, time
from pathlib import Path
import chess, chess.pgn

def load(path, name):
 spec=importlib.util.spec_from_file_location(name,path)
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 return module

def train(a):
 rng=random.Random(a.seed);source=Path(a.bot);out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
 probe=load(source,'probe');weights=list(probe.RL_WEIGHTS);initial=weights[:]
 records=[]
 def value(module,board):
  features=module.rl_features(board)
  base=module._base_eval(board)*(1 if board.turn else -1) if hasattr(module,'_base_eval') else module._base_white(board)
  return math.tanh((base+sum(w*x for w,x in zip(weights,features)))/600),features
 for game_index in range(a.games):
  # These training positions are separate from the published benchmark positions.
  position=rng.choice([n for n in range(960) if n not in (121,327,407,518,790)])
  modules=[load(source,'white'),load(source,'black')]
  board=chess.Board.from_chess960_pos(position);game=chess.pgn.Game();game.setup(board);node=game
  game.headers.update({'Event':'Offline TD self-play','White':'TD learner','Black':'TD learner','Chess960Position':str(position)})
  squared_error=0;updates=0
  for ply in range(200):
   module=modules[0 if board.turn else 1]
   for m in modules:m.RL_WEIGHTS=weights[:]
   prediction,features=value(module,board)
   if ply < 30 and rng.random()<a.epsilon: move=rng.choice(list(board.legal_moves))
   else: move=module.get_move(board,a.time)
   if move not in board.legal_moves: raise RuntimeError('Illegal training move')
   board.push(move);node=node.add_variation(move)
   outcome=board.outcome()
   terminal=outcome is not None or board.is_fifty_moves() or board.is_repetition(3) or ply==199
   reward=(1 if outcome.winner else -1) if outcome is not None and outcome.winner is not None else 0
   target=reward if terminal else .997*value(module,board)[0]
   error=target-prediction;squared_error+=error*error;updates+=1
   # Semi-gradient TD(0); only the current estimate's gradient is applied.
   # Small L2 pull and a clamp keep this short run conservative.
   for j,x in enumerate(features):
    gradient=(1-prediction*prediction)*x/600
    weights[j]=round(max(0,min(60,weights[j]+a.rate*error*gradient-.0001*(weights[j]-initial[j]))),8)
   if terminal:
    game.headers['Result']=outcome.result() if outcome is not None else '1/2-1/2'
    break
  record={'game':game_index+1,'position':position,'plies':len(board.move_stack),'result':game.headers['Result'],'td_mse':squared_error/max(1,updates),'weights':weights[:]}
  records.append(record)
  with (out/'training.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
  with (out/'training.pgn').open('a') as f:f.write(str(game)+'\n\n')
  print(json.dumps(record),flush=True)
 text=source.read_text();text=re.sub(r'^RL_WEIGHTS = \[.*?\]$',f'RL_WEIGHTS = {weights!r}',text,flags=re.M)
 (out/'bot.py').write_text(text)
 (out/'weights.json').write_text(json.dumps({'algorithm':'on-policy semi-gradient TD(0)','seed':a.seed,'games':a.games,'seconds_per_move':a.time,'epsilon':a.epsilon,'learning_rate':a.rate,'initial':initial,'learned':weights,'note':'Short experimental run. Strength must be evaluated on held-out games.'},indent=2)+'\n')

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--bot',required=True);p.add_argument('--output',required=True)
 p.add_argument('--games',type=int,default=24);p.add_argument('--time',type=float,default=.015)
 p.add_argument('--seed',type=int,default=20261205);p.add_argument('--epsilon',type=float,default=.10);p.add_argument('--rate',type=float,default=8.0)
 train(p.parse_args())
