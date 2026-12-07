# Chessbot development and testing kit

**No Magnus-level or Elo improvement is claimed. Keep the original bots as the
strength baselines.** The first revisions and the lighter cached/corrected
candidates did not beat their originals consistently in the recorded comparisons.

- `REPORT.txt`: complete results, failures, fixes, training method and limitations.
- `clockwork-candidate.zip`, `challenger-candidate.zip`: officially validated,
  experimental single-file candidates. Each contains only bot.py and README.md.
- `clockwork/`, `challenger/`: candidate source and explanation.
- `baselines/`: unmodified original bot sources.
- `training/`: actual TD(0) trainer, 48 self-play games, learned weights and exports.
- `experiments/`: more extensive revisions, including unsuccessful ones.
- `reports/`: JSONL results, PGNs, regression/validation logs and final file hashes.
- `RUN.md`: commands for local play, training, benchmarking and packaging.

The reinforcement-learning hooks are present in both candidates, but their extra
weights default to zero. The learned v2 exports remain separate experiments;
they are not silently substituted for the stronger original playing policies.
Training is entirely offline and is never invoked during a competition move.

The candidates passed the official runtime/static validator; that establishes
basic compatibility, not strength or organiser code-similarity clearance.
Nothing has been submitted to the competition.
