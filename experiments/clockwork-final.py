"""Original Chess960 search bot. Only chess and Python's standard library."""
import time
import chess

NAME = "Clockwork960 v2"
VALUE = (0, 100, 320, 335, 500, 950, 0)
PHASE = (0, 0, 1, 1, 2, 4, 0)
MATE = 100000
INF = 200000
MAX_PLY = 80
# Position -> preferred move only, never a history-dependent cached score.
MOVE_CACHE = {}
CACHE_LIMIT = 16000
PAWN_CACHE = {}
SCORE_CACHE = {}
SCORE_LIMIT = 18000
EVAL_CACHE = {}


def make_tables():
    """Small, original formula-based piece-square bonuses, not external data."""
    mid, end = [[0] * 64 for _ in range(7)], [[0] * 64 for _ in range(7)]
    for square in range(64):
        f, r = square % 8, square // 8
        center = 7 - abs(2 * f - 7) - abs(2 * r - 7)
        file_center = 7 - abs(2 * f - 7)
        mid[1][square] = 7 * r + 3 * file_center - (12 if r == 1 and f in (3, 4) else 0)
        end[1][square] = 10 * r + 3 * r * r + file_center
        mid[2][square] = 7 * center - (12 if r == 0 else 0)
        end[2][square] = 5 * center
        mid[3][square] = 4 * center + 3 * r
        end[3][square] = 4 * center
        mid[4][square] = 2 * file_center + (18 if r == 6 else 0)
        end[4][square] = 2 * center + 3 * r
        mid[5][square] = 2 * center - 2 * r
        end[5][square] = 4 * center
        mid[6][square] = -6 * center - 10 * r
        end[6][square] = 8 * center
    return mid, end


MG, EG = make_tables()


def _base_eval(board):
    """Centipawns from the side to move; blend opening/endgame king needs."""
    mg, eg, phase = 0, 0, 0
    for color in (chess.WHITE, chess.BLACK):
        sign = 1 if color else -1
        own = board.occupied_co[color]
        pawns = board.pawns & own
        enemy_pawns = board.pawns & board.occupied_co[not color]
        pawn_files = [(pawns & chess.BB_FILES[f]).bit_count() for f in range(8)]
        for piece in range(1, 7):
            pieces = board.pieces_mask(piece, color)
            count = pieces.bit_count()
            phase += PHASE[piece] * count
            for sq in chess.scan_forward(pieces):
                relative = sq if color else sq ^ 56
                mg += sign * (VALUE[piece] + MG[piece][relative])
                eg += sign * (VALUE[piece] + EG[piece][relative])
                if piece == chess.ROOK:
                    file_mask = chess.BB_FILES[sq % 8]
                    if not pawns & file_mask:
                        mg += sign * (22 if not enemy_pawns & file_mask else 12)
                        eg += sign * 10
                elif piece in (chess.KNIGHT, chess.BISHOP):
                    mobility = (board.attacks_mask(sq) & ~own).bit_count()
                    mg += sign * 3 * mobility
                    eg += sign * 2 * mobility
            if piece == chess.BISHOP and count >= 2:
                mg += sign * 28
                eg += sign * 42
        pm, pe = pawn_score(pawns, enemy_pawns, color)
        mg += sign * pm
        eg += sign * pe
        king = board.king(color)
        if king is not None:
            # Pawn shield follows the actual king, so shuffled starts are fine.
            rank = king // 8 + (1 if color else -1)
            if 0 <= rank < 8:
                for f in range(max(0, king % 8 - 1), min(8, king % 8 + 2)):
                    if pawns & chess.BB_SQUARES[rank * 8 + f]:
                        mg += sign * 13
    phase = min(24, phase)
    score = (mg * phase + eg * (24 - phase)) // 24
    return (score if board.turn else -score) + 8


def position_key(board):
    # Used only for ordering: variant-specific state cannot corrupt a score.
    return (board.pawns, board.knights, board.bishops, board.rooks,
            board.queens, board.kings, board.occupied_co[chess.WHITE],
            board.occupied_co[chess.BLACK], board.turn, board.castling_rights,
            board.ep_square if board.ep_square is not None and board.has_legal_en_passant() else None, board.promoted)


class SearchExpired(Exception):
    pass


class Search:
    def __init__(self, board, deadline):
        self.board = board
        self.deadline = deadline
        self.nodes = 0
        self.killers = [[None, None] for _ in range(MAX_PLY + 1)]
        self.history = {}
        self.standard = type(board) is chess.Board
        self.saved_histories = []
        self.repetitions = {}
        history_board = board.copy()
        for _ in range(min(len(board.move_stack), board.halfmove_clock) + 1):
            key = position_key(history_board)
            self.repetitions[key] = self.repetitions.get(key,0)+1
            if not history_board.move_stack: break
            history_board.pop()
        self.context = 0
        for key,count in self.repetitions.items(): self.context ^= hash((key,count))

    def push(self, move):
        irreversible = self.board.is_irreversible(move)
        self.board.push(move)
        key = position_key(self.board)
        if irreversible:
            self.saved_histories.append((self.repetitions,self.context))
            self.repetitions = {key:1}
            self.context = hash((key,1))
            return
        self.saved_histories.append(None)
        old = self.repetitions.get(key,0)
        if old: self.context ^= hash((key,old))
        self.repetitions[key] = old+1
        self.context ^= hash((key,old+1))

    def pop(self):
        saved = self.saved_histories.pop()
        if saved is not None:
            self.repetitions,self.context = saved
        else:
            key = position_key(self.board)
            count = self.repetitions[key]
            self.context ^= hash((key,count))
            if count == 1: del self.repetitions[key]
            else:
                self.repetitions[key] = count-1
                self.context ^= hash((key,count-1))
        self.board.pop()

    def tick(self):
        self.nodes += 1
        if time.perf_counter() >= self.deadline:
            raise SearchExpired

    def terminal(self, ply):
        b = self.board
        if self.standard:
            if self.repetitions.get(position_key(b),0) >= 3:
                # Mate has precedence over draw thresholds.
                return -MATE+ply if b.is_checkmate() else 0
            if b.is_insufficient_material(): return 0
            if b.halfmove_clock >= 100 and b.is_fifty_moves(): return 0
        else:
            outcome = b.outcome()
            if outcome is not None:
                if outcome.winner is None: return 0
                return MATE-ply if outcome.winner == b.turn else -MATE+ply
            if b.is_fifty_moves() or b.is_repetition(3): return 0
        if len(b.move_stack) >= 200:
            return -MATE+ply if b.is_checkmate() else 0
        return None

    def order(self, moves, preferred, ply):
        b = self.board
        killers = self.killers[min(ply, MAX_PLY)]
        def priority(move):
            if move == preferred:
                return 10000000
            score = 0
            if b.is_capture(move):
                victim = b.piece_type_at(move.to_square) or chess.PAWN
                attacker = b.piece_type_at(move.from_square) or chess.PAWN
                score = 100000 + 16 * VALUE[victim] - VALUE[attacker]
            if move.promotion:
                score += 90000 + VALUE[move.promotion]
            if not score:
                if move == killers[0]:
                    return 80000
                if move == killers[1]:
                    return 70000
                score = self.history.get((b.turn, move), 0)
            return score
        return sorted(moves, key=priority, reverse=True)

    def quiescence(self, alpha, beta, ply, remaining=8):
        self.tick()
        terminal = self.terminal(ply)
        if terminal is not None:
            return terminal
        b = self.board
        checked = b.is_check()
        moves = list(b.legal_moves)
        if not moves:
            outcome = b.outcome()
            return 0 if outcome is None or outcome.winner is None else (MATE-ply if outcome.winner==b.turn else -MATE+ply)
        if ply >= MAX_PLY:
            return evaluate(b)
        if not checked:
            stand = evaluate(b)
            if stand >= beta:
                return stand
            alpha = max(alpha, stand)
            if remaining <= 0:
                return alpha
        # In check search ALL evasions; a stand-pat score is not legal.
        if not checked:
            moves = [m for m in moves if m.promotion or b.is_capture(m)]
        for move in self.order(moves, None, ply):
            if self.standard and not checked and not move.promotion:
                victim = b.piece_type_at(move.to_square) or chess.PAWN
                if stand + VALUE[victim] + 200 < alpha and not b.gives_check(move):
                    continue
            self.push(move)
            try:
                score = -self.quiescence(-beta, -alpha, ply + 1, remaining - 1)
            finally:
                self.pop()
            if score >= beta:
                return score
            alpha = max(alpha, score)
        return alpha

    def negamax(self, depth, alpha, beta, ply):
        self.tick()
        terminal = self.terminal(ply)
        if terminal is not None:
            return terminal
        if ply >= MAX_PLY:
            return evaluate(self.board)
        if depth <= 0:
            return self.quiescence(alpha, beta, ply)
        if depth == 1 and ply < 5 and self.board.is_check(): depth += 1
        b = self.board
        key = position_key(b)
        alpha_start = alpha
        ttkey = (key, b.halfmove_clock, len(b.move_stack), self.context)
        entry = SCORE_CACHE.get(ttkey) if self.standard else None
        if entry and entry[0] >= depth:
            _, bound, value = entry
            if value > MATE-MAX_PLY: value -= ply
            elif value < -MATE+MAX_PLY: value += ply
            if bound == 0 or (bound == 1 and value >= beta) or (bound == 2 and value <= alpha): return value
        moves = self.order(list(b.legal_moves), MOVE_CACHE.get(key), ply)
        if not moves:
            outcome = b.outcome()
            return 0 if outcome is None or outcome.winner is None else (MATE-ply if outcome.winner==b.turn else -MATE+ply)
        checked = b.is_check()
        if self.standard and not checked and beta-alpha == 1 and depth <= 2 and abs(beta) < MATE-MAX_PLY:
            static = evaluate(b)
            if static-160*depth >= beta: return static-160*depth
        best, best_move = -INF, None
        color = b.turn
        for index, move in enumerate(moves):
            quiet = not move.promotion and not b.is_capture(move)
            self.push(move)
            try:
                # Reduce only late, quiet, non-checking standard-chess moves.
                reduce = (self.standard and depth >= 3 and index >= 4 and
                          quiet and not checked and not b.is_check())
                if index == 0:
                    score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
                else:
                    score = -self.negamax(depth - 1 - int(reduce), -alpha - 1, -alpha, ply + 1)
                    if reduce and score > alpha:
                        score = -self.negamax(depth - 1, -alpha - 1, -alpha, ply + 1)
                    if alpha < score < beta:
                        score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            finally:
                self.pop()
            if score > best:
                best, best_move = score, move
            alpha = max(alpha, score)
            if alpha >= beta:
                if quiet:
                    killers = self.killers[ply]
                    if move != killers[0]:
                        killers[1], killers[0] = killers[0], move
                    hkey = (color, move)
                    self.history[hkey] = min(60000, self.history.get(hkey, 0) + depth * depth)
                break
        if best_move is not None:
            if len(MOVE_CACHE) >= CACHE_LIMIT:
                MOVE_CACHE.clear()
            MOVE_CACHE[key] = best_move
            if self.standard:
                value = best + ply if best > MATE-MAX_PLY else best-ply if best < -MATE+MAX_PLY else best
                bound = 2 if best <= alpha_start else 1 if best >= beta else 0
                if len(SCORE_CACHE) >= SCORE_LIMIT: SCORE_CACHE.clear()
                SCORE_CACHE[ttkey] = (depth,bound,value)
        return best

    def root(self, depth, moves):
        scores = []
        alpha = -INF
        for move in moves:
            self.tick()
            self.push(move)
            try:
                score = -self.negamax(depth - 1, -INF, -alpha, 1)
            finally:
                self.pop()
            scores.append((score, move))
            alpha = max(alpha, score)
        scores.sort(key=lambda item: item[0], reverse=True)
        return scores[0][1], scores[0][0], [move for _, move in scores]


def get_move(board: chess.Board, time_limit: float) -> chess.Move:
    """Return a legal move, leaving the supplied board and history intact."""
    started = time.perf_counter()
    legal = list(board.legal_moves)
    if not legal:
        raise ValueError("get_move requires a position with at least one legal move")
    if len(legal) == 1 or time_limit <= 0.005:
        return legal[0]
    # Reserve 30% for timing jitter/cleanup, independently of arena tolerance.
    deadline = started + max(0.0, min(time_limit * 0.70, time_limit - 0.01))
    search = Search(board, deadline)
    ordered = search.order(legal, MOVE_CACHE.get(position_key(board)), 0)
    best = ordered[0]
    for depth in range(1, MAX_PLY):
        iteration_start = time.perf_counter()
        if iteration_start >= deadline:
            break
        try:
            candidate, score, ordered = search.root(depth, ordered)
        except SearchExpired:
            break
        best = candidate
        if score >= MATE - MAX_PLY:
            break
        # Avoid beginning an iteration unlikely to finish. The hard deadline
        # still applies at every node if the estimate is optimistic.
        elapsed = time.perf_counter() - iteration_start
        if time.perf_counter() + elapsed * 1.3 >= deadline:
            break
    return best

# Offline TD learning adjusts these three transparent scalar weights.
RL_WEIGHTS = [15.76995717, 10.00924644, 4.61588474]

def rl_features(board):
    """Same TD features, computed with attack unions rather than repeated queries."""
    kings = [board.king(False), board.king(True)]
    rings = [(chess.BB_KING_ATTACKS[k] | chess.BB_SQUARES[k]) if k is not None else 0 for k in kings]
    attacks = [0,0]
    pressures = [0,0]
    for color in (False,True):
        own = board.occupied_co[color]
        pawns = board.pawns & own
        if color:
            attack = ((pawns & ~chess.BB_FILE_A) << 7 | (pawns & ~chess.BB_FILE_H) << 9) & chess.BB_ALL
        else:
            attack = (pawns & ~chess.BB_FILE_A) >> 9 | (pawns & ~chess.BB_FILE_H) >> 7
        pressure = 0
        for sq in chess.scan_forward(own & ~board.pawns):
            mask = board.attacks_mask(sq)
            attack |= mask
            piece = board.piece_type_at(sq)
            weight = 1 if piece in (2,3) else 2 if piece==4 else 3 if piece==5 else 0
            pressure += weight * (mask & rings[not color]).bit_count()
        attacks[color] = attack
        pressures[color] = min(24,pressure)
    danger = threat = chase = 0
    for color in (False,True):
        sign = 1 if color else -1
        own = board.occupied_co[color]
        enemy = board.occupied_co[not color]
        danger -= sign * pressures[not color] * (1.0 if board.queens & enemy else .35)
        loose = own & attacks[not color] & ~attacks[color]
        for piece in (2,3,4,5):
            threat -= sign * piece * (loose & board.pieces_mask(piece,color)).bit_count()
    wk,bk = kings[True],kings[False]
    if wk is not None and bk is not None and board.occupied.bit_count() <= 10:
        values=(0,1,3,3,5,9,0)
        material=sum(values[p]*(board.pieces_mask(p,True).bit_count()-board.pieces_mask(p,False).bit_count()) for p in range(1,6))
        if abs(material)>=4:
            loser=bk if material>0 else wk
            edge=max(abs(2*(loser%8)-7),abs(2*(loser//8)-7))
            distance=abs(wk%8-bk%8)+abs(wk//8-bk//8)
            chase=(1 if material>0 else -1)*(edge+14-distance)
    return (danger,threat,chase)


def rl_adjustment(board):
    return int(sum(w*f for w,f in zip(RL_WEIGHTS, rl_features(board))))


def evaluate(board):
    standard = type(board) is chess.Board
    key = (position_key(board), tuple(RL_WEIGHTS)) if standard else None
    if standard:
        cached = EVAL_CACHE.get(key)
        if cached is not None: return cached
    adjustment = rl_adjustment(board) if standard else 0
    score = _base_eval(board) + (adjustment if board.turn else -adjustment)
    if standard:
        if len(EVAL_CACHE) >= 12000: EVAL_CACHE.clear()
        EVAL_CACHE[key] = score
    return score


PAWN_FRONT = {}
for _color in (True, False):
    for _sq in range(64):
        _f, _r = _sq % 8, _sq // 8
        _files = chess.BB_FILES[_f]
        if _f: _files |= chess.BB_FILES[_f-1]
        if _f < 7: _files |= chess.BB_FILES[_f+1]
        _ahead = ((chess.BB_ALL << ((_r+1)*8)) & chess.BB_ALL) if _color else (1 << (_r*8))-1
        PAWN_FRONT[_color, _sq] = _files & _ahead

def pawn_score(pawns, enemy, color):
    key = (pawns, enemy, color)
    cached = PAWN_CACHE.get(key)
    if cached is not None: return cached
    mg = eg = 0
    for f in range(8):
        count = (pawns & chess.BB_FILES[f]).bit_count()
        if count > 1:
            mg -= 9*(count-1); eg -= 14*(count-1)
        adjacent = (chess.BB_FILES[f-1] if f else 0) | (chess.BB_FILES[f+1] if f < 7 else 0)
        if count and not pawns & adjacent:
            mg -= 12*count; eg -= 16*count
    for sq in chess.scan_forward(pawns):
        rank = sq//8 if color else 7-sq//8
        if not enemy & PAWN_FRONT[color, sq]:
            mg += 2*rank*rank; eg += 5*rank*rank
    if len(PAWN_CACHE) >= 8000: PAWN_CACHE.clear()
    PAWN_CACHE[key] = (mg,eg)
    return mg,eg
