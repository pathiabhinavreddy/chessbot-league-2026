# Run, test, and train

Use Python 3.11. Install `chess==1.11.2`. Get the unchanged official starter kit:

```sh
git clone https://github.com/amritas191106/chessbot-league-starter-kit.git starter-kit
python -m pip install -r requirements.txt
```

From this development folder, play the two revised bots:

```sh
python starter-kit/play_local.py --me clockwork --vs challenger/bot.py --games 4 --seed 2026 --time 0.25 --pgn match.pgn
```

Behavioral regressions and the complete sequential screening suite:

```sh
python test_regressions.py
python run_suite.py --kit starter-kit --baseline-dir baselines
```

Stockfish is needed only for the five optional practice opponents. On macOS:
`brew install stockfish`. It must never be put into a submitted bot. The benchmark
uses the official wrappers and referee, with 0.25 s per move and swapped colours.
The suite writes JSONL and PGN results into a fresh timestamped runs/ folder.
Pass --output-dir to resume a specific run. The benchmark refuses to reuse an
output file for changed or unversioned bot source or a different move budget.
Do not run training or other matches concurrently with timing tests.

For a longer offline reinforcement-learning experiment:

```sh
python training/train.py --bot clockwork/bot.py --output training/new-clockwork --games 100 --time 0.05 --seed 20261207
python training/train.py --bot challenger/bot.py --output training/new-challenger --games 100 --time 0.05 --seed 20261208
```

Each output folder contains a candidate bot.py, learned weights, learning traces
and the self-play PGNs. This is actual on-policy TD(0): the next position's value
(or the final win/draw/loss reward) updates the current estimate. Epsilon-greedy
exploration occasionally chooses a random legal move during the first 30 plies.
Only three transparent evaluation coefficients are trained. There is no neural
network or outside dataset. More training can make performance worse, so compare
candidates on unseen starting positions before replacing a bot.

Do not treat the practice setting names as human ratings. The included match
sample is too small to establish Elo or grandmaster strength. See REPORT.txt for
observed wins, losses, timeouts and validation results.

To rebuild the official archives after any edit:

```sh
python finalize.py --kit starter-kit
```

Only bot.py and README.md enter each submission ZIP. Training, test scripts,
Stockfish, logs and original baselines stay outside it. Nothing has been uploaded
to the competition. Choose one bot for the team's single allowed submission.
