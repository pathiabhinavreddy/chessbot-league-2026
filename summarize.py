"""Report all measured outcomes, including unsuccessful experiments."""
import json,platform
from pathlib import Path
root=Path(__file__).resolve().parent
names=['clockwork-original','clockwork-v2','challenger-original','challenger-v2']
rows={name:[json.loads(s) for s in (root/'reports'/f'{name}.jsonl').read_text().splitlines()] for name in names}
lines=['CHESSBOT TESTING, REVISIONS AND REINFORCEMENT LEARNING','',
 'Decision: retain the original bots as strength baselines. No consistent Elo or',
 'playing-strength gain was demonstrated by the tested revisions. Magnus-level',
 'strength was not achieved and is not claimed.',
 '', 'DELIVERABLES',
 'clockwork/bot.py: original playing policy plus a bounded static-evaluation cache',
 'and an offline-learning hook. The three extra feature weights default to zero.',
 'challenger/bot.py: preserves the original main policy, fixes deep quiescence',
 'check handling and three-check evaluation sign, adds bounded caches and a small-',
 'budget legal fallback. Some original draw/pruning approximations are retained.',
 'Both are experimental candidates; their ZIPs are not recommendations to replace',
 'the originals for competition. The originals are preserved under baselines/.',
 'training/: rerunnable TD(0) trainer, 48 self-play games, traces and learned exports.',
 'experiments/: the more extensive search/evaluation revisions, including failures.',
 '', f'Runtime: Python {platform.python_version()}, chess 1.11.2, macOS arm64.',
 'Official starter kit: https://github.com/amritas191106/chessbot-league-starter-kit',
 'Kit commit: ec76d42f8cdc83a046f46d238c18ba48bd2c739e',
 'Stockfish 19 was installed only for local practice. No submitted bot calls it.',
 '', 'COMPLETE OPPONENT SCREENING',
 '80 games: each original and each initial v2 revision played both colours against',
 'all ten included bot targets (including the template) at 0.25 s/move, position 407.',
 'The v2 columns refer to snapshots in experiments/, not the final cached candidates.',
 'Each cell is score/games. A setting name such as stockfish1500 is not our bot Elo.','']
lines.append(f'{"Opponent":22}'+''.join(f'{n:22}' for n in names))
for opp in ['template','random','greedy','level1','level2','stockfish-skill0','stockfish1320','stockfish1500','stockfish2100','stockfish2800']:
 line=f'{opp:22}'
 for name in names:
  rr=[r for r in rows[name] if r['opponent']==opp]
  line+=f'{sum(r["score"] for r in rr):g}/{len(rr)}'.ljust(22)
 lines.append(line)
lines+=['','DIRECT COMPARISONS AND LEARNING ABLATIONS',
 'Each candidate below played its original unless the label says RL ablation or',
 'final-headtohead. Speed comparisons used fresh positions 253 and 684; the other',
 'direct comparisons used 121 and 327. Each used both colours at 0.25 s/move.',
 'RL ablations compare learned versus manual weights within v2, before the larger',
 'timing reserve. final-headtohead compares the two initial v2 revisions.','']
comparison_paths=sorted(p for p in (root/'reports').glob('*.jsonl') if p.stem not in names)
for p in comparison_paths:
 rr=[json.loads(line) for line in p.read_text().splitlines()]
 lines.append(f'{p.stem}: {sum(r["score"] for r in rr):g}/{len(rr)}; '+', '.join(f'{sum(r["score"]==s for r in rr)} {label}' for s,label in [(1,'wins'),(.5,'draws'),(0,'losses')]))
 for r in rr:
  if r['error']:lines.append('  Execution outcome: '+r['reason']+'; candidate score '+str(r['score']))
lines+=['','Selected candidates against originals: Clockwork cached 1.5/4; Challenger',
 'corrected/cached 0.5/4. These short results do not justify claiming an improvement.',
 '', 'EXECUTION FAILURES IN THE SCREENING (included in scores, not hidden)']
for name,rr in rows.items():
 bad=[r for r in rr if r['error']]
 lines.append(name+': '+str(len(bad)))
 for r in bad:lines.append(f'  vs {r["opponent"]}, {"White" if r["white"] else "Black"}, {r["reason"]}, score {r["score"]}')
lines+=['','Timeouts occurred during some desktop runs. Concurrent training/match runs',
 'were excluded and subsequent matches were sequential. Timing spikes also occurred',
 'in some sequential matches; their root cause was not conclusively isolated.',
 'Wins caused by opponent timeouts are not evidence of chess strength.',
 '', 'CORRECTNESS AND PERFORMANCE FINDINGS',
 'The original challenger scored a checkmated quiescence position at qdepth 4 as',
 '-1091 (ordinary evaluation); the corrected version returns -99995 (mate).',
 'Giving White two checks in Three-check originally contributed -260 for White;',
 'the correction gives +260. Reproductions are in reports/bug-reproductions.json.',
 'The attack-union feature optimization matched the original features on sampled',
 'positions from 20 random games and reduced that routine from 0.0287 to 0.0140 s',
 'in a small microbenchmark. This is not a whole-engine speed/strength measurement.',
 'Fully draw-history-sensitive caches, extra positional features and conservative',
 'root completion policies were implemented but did not demonstrate a strength gain.',
 '', 'REINFORCEMENT LEARNING',
 'Both learners completed 24 self-play games. On-policy semi-gradient TD(0),',
 'epsilon 0.10 during the first 30 plies, discount 0.997, learning rate 8.0,',
 '15 ms move budget. Only three scalar weights are learned: king pressure,',
 'undefended-piece threats and endgame king proximity. No neural network, teacher',
 'engine, outside game dataset, opening book or packed weight file is used.',
 'Clockwork learned [15.76995717, 10.00924644, 4.61588474].',
 'Challenger learned [17.14392361, 9.30391937, 4.7052566].',
 'The small within-v2 ablations favoured the learned weights, but the whole v2',
 'architecture underperformed the originals. This does not isolate TD learning as',
 'the cause. The learned exports remain experimental and are not enabled in the',
 'selected candidates. Seeds fix exploration choices, not wall-clock search depth.',
 '', 'VALIDATION AND REPRODUCTION']
for name in ('clockwork','challenger'):
 p=root/'reports'/f'{name}-validation.txt'
 log=p.read_text() if p.exists() else ''
 lines.append(name+': '+('official full validator PASSED' if 'PASSED:' in log else 'validation pending or failed; inspect log'))
 for line in log.splitlines():
  if 'peak memory' in line or 'WARN' in line:lines.append('  '+line.strip())
p=root/'reports/regressions.txt';log=p.read_text() if p.exists() else ''
lines.append('Behavioral regressions: '+('PASSED' if '\nOK\n' in log else 'inspect reports/regressions.txt'))
lines+=['Budget checks include 0.02, 0.25, 0.5 and 1.0 s. The official strict validator',
 'tests all eight non-standard rule sets included in the kit. These are compatibility',
 'smoke tests, not proof of competitive variant strength.',
 'Final archive hashes and source sizes are in reports/manifest.json.',
 'RUN.md explains local play, sequential benchmarks, training and packaging.',
 '', 'LIMITATIONS',
 'No measured absolute Elo. Screening used only one starting position per external',
 'opponent; selection comparisons are also small and not statistically conclusive.',
 'House levels 3-7 and the unreleased finals rule are unavailable in the public repo.',
 'The official code scan is not the organiser code-similarity test; the supplied',
 'challenger tables/code retain their original provenance.',
 'No competition submission was uploaded. Choose only one bot for the team.']
all_rows=sum(len(rr) for rr in rows.values())+sum(len(p.read_text().splitlines()) for p in comparison_paths)
lines.insert(8,f'Recorded comparison/screening games: {all_rows}; separate self-play training games: 48.')
(root/'REPORT.txt').write_text('\n'.join(lines)+'\n')
print('Wrote REPORT.txt;',all_rows,'recorded comparison/screening games')
