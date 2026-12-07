# Clockwork960 cached candidate

Experimental performance update to the original Clockwork960 bot. Requires Python
3.11 and chess 1.11.2. Entry point: get_move(board, time_limit). Only bot.py runs.

The original iterative-deepening negamax, alpha-beta/PVS, quiescence, move ordering,
late-move reductions, handcrafted evaluation and 20% timing reserve are retained.
The change is a bounded 12,000-entry static-evaluation cache: repeated evaluations
of the same position reuse the result. The key includes the evaluation weights.
Caller-board restoration on timeout is preserved. No external files are read.

The offline TD(0) trainer can tune three additional transparent features: king
pressure, undefended-piece threats and king proximity in winning endgames. Their
RL_WEIGHTS default to zero here, intentionally preserving the original evaluation.
The actual 24-game learned experiments are supplied separately under training/.
They are not enabled in this candidate because the broader revised architecture
did not beat the original consistently. No neural network or pretrained model is
used. There is no promise that training more games improves playing strength.

This candidate scored 1.5/4 against the original on positions 121 and 327 at
0.25 s/move. That small result does not establish an Elo gain. Keep the original
as the competition fallback; see REPORT.txt for all measured results and limits.

Viva: explain negamax, alpha-beta bounds, the horizon effect, quiescence check
evasions, static versus search-score caches, phase interpolation, and TD learning's
target-minus-prediction update. Evaluation weights are not calibrated ratings.

Use the official starter kit's make_submission.py to package bot.py and this
README.md. The trainer, tests and local Stockfish opponents never enter the ZIP.
