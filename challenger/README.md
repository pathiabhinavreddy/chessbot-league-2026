# Challenger corrected/cached candidate

Experimental update to the user-supplied challenger, preserving its main search
policy. Requires Python 3.11 and chess 1.11.2. Entry point: get_move(board,time_limit).
This is not a claim of authorship or originality of the supplied source/tables.

Corrections: quiescence handles checks beyond depth 3 instead of standing pat in
check; a maximum-ply guard prevents unbounded check sequences; stalemate and
insufficient material are recognised in quiescence; the three-check scoring sign
is corrected. Giving White two checks now gives White a positive adjustment.
Very small move budgets return an immediate legal move.

Performance/memory: added a bounded 12,000-entry static-evaluation cache, capped the
transposition table at 48,000 entries and the pawn cache at 12,000, and enforce caps
at insertion rather than only between turns. The board supplied by the caller is
copied before search, as in the original.

This candidate retains the original pruning, null moves, partial root-iteration
selection and approximate draw-avoidance heuristics. In particular, the inherited
search can score a second occurrence as draw-like, and search-score reuse is not
fully keyed by draw history. These are search approximations, not changes to the
referee's rules or legal moves. Fully history-sensitive variants were implemented
and tested separately, but lost substantial strength in this short time control;
they remain in experiments/ for review, not as the selected default.

An offline TD(0) trainer and 24-game learned experiment are provided separately.
Three transparent RL_WEIGHTS default to zero here to preserve the original
static policy. No neural network, pretrained model, outside dataset, file reads,
network access or external engine is used by bot.py. The local Stockfish practice
opponents and training scripts are never part of the submitted bot.

See REPORT.txt for actual comparisons, including losses and timeouts. These tests
do not establish an Elo gain or grandmaster strength. Keep the original as a
fallback until a larger comparison supports replacement. Static/runtime validation
is not the organiser's code-similarity clearance.

Package only bot.py and this README.md using the official make_submission.py.
Both team members should understand the inherited search and these corrections.
