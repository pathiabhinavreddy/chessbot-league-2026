"""Behavioral regressions for both variants, including previous failure states."""
import importlib.util, sys, time, unittest
from pathlib import Path
import chess,chess.variant
ROOT=Path(__file__).parent

def load(name):
 spec=importlib.util.spec_from_file_location(name,ROOT/name/'bot.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

class Regressions(unittest.TestCase):
 def setUp(self):self.bots=[load('clockwork'),load('challenger')]
 def test_mates_captures_and_board_preservation(self):
  for bot in self.bots:
   for fen in ['6k1/8/8/8/8/8/q4PPP/6K1 b - - 0 1','7k/8/5KQ1/8/8/8/8/8 w - - 0 1']:
    b=chess.Board(fen,chess960=True);before=b.fen(),list(b.move_stack)
    move=bot.get_move(b,.25);self.assertEqual(before,(b.fen(),list(b.move_stack)));b.push(move);self.assertTrue(b.is_checkmate())
 def test_all_starting_positions(self):
  for bot in self.bots:
   for index in range(960):
    b=chess.Board.from_chess960_pos(index);move=bot.get_move(b,.001);self.assertIn(move,b.legal_moves)
 def test_variant_legality(self):
  for bot in self.bots:
   for cls in [chess.variant.AtomicBoard,chess.variant.ThreeCheckBoard,chess.variant.SuicideBoard,chess.variant.CrazyhouseBoard,chess.variant.KingOfTheHillBoard]:
    b=cls.from_chess960_pos(407);before=b.fen();m=bot.get_move(b,.03);self.assertIn(m,b.legal_moves);self.assertEqual(b.fen(),before)
 def test_challenger_quiescence_mate_after_three_checks(self):
  m=self.bots[1];m._b=chess.Board('7k/6Q1/5K2/8/8/8/8/8 b - - 0 1');m._deadline=time.perf_counter()+1;m._root_ply=0
  self.assertLess(m._qs(-m.INF,m.INF,5,4),-m.MATE_T)
 def test_challenger_threecheck_sign(self):
  m=self.bots[1];b=chess.variant.ThreeCheckBoard();b.remaining_checks[True]=1;b.remaining_checks[False]=3
  self.assertGreater(m._vadj(b,'3check'),0)
 def test_clockwork_actual_repetition(self):
  m=self.bots[0];b=chess.Board()
  for move in ['g1f3','g8f6','f3g1','f6g8']*2:b.push_uci(move)
  search=m.Search(b,time.perf_counter()+1);self.assertEqual(search.terminal(0),0)
  fresh=chess.Board(b.fen());other=m.Search(fresh,time.perf_counter()+1)
  self.assertIsNone(other.terminal(0))
 def test_deadlines_and_history(self):
  for bot in self.bots:
   b=chess.Board.from_chess960_pos(327)
   for limit in [.02,.25,.5,1.0]:
    before=b.fen(),list(b.move_stack);start=time.perf_counter();move=bot.get_move(b,limit)
    self.assertLess(time.perf_counter()-start,limit+.05);self.assertIn(move,b.legal_moves);self.assertEqual(before,(b.fen(),list(b.move_stack)));b.push(move)

if __name__=='__main__':unittest.main(verbosity=2)
