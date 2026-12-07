"""Original Chess960 search bot. Only chess and Python's standard library."""
import time
import chess

NAME = "Clockwork960"
VALUE = (0, 100, 320, 335, 500, 950, 0)
PHASE = (0, 0, 1, 1, 2, 4, 0)
MATE = 100000
INF = 200000
MAX_PLY = 80
# Position -> preferred move only, never a history-dependent cached score.
MOVE_CACHE = {}
CACHE_LIMIT = 24000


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
                if piece == chess.PAWN:
                    f, r = sq % 8, relative // 8
                    adjacent = ((chess.BB_FILES[f - 1] if f else 0) |
                                (chess.BB_FILES[f + 1] if f < 7 else 0))
                    if not pawns & adjacent:
                        mg -= sign * 12
                        eg -= sign * 16
                    if pawn_files[f] > 1:
                        mg -= sign * 9
                        eg -= sign * 14
                    front = ((chess.BB_ALL << ((sq // 8 + 1) * 8)) & chess.BB_ALL
                             if color else (1 << ((sq // 8) * 8)) - 1)
                    if not enemy_pawns & (adjacent | chess.BB_FILES[f]) & front:
                        mg += sign * (r * r * 2)
                        eg += sign * (r * r * 5)
                elif piece == chess.ROOK:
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
            board.ep_square, board.promoted)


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

    def tick(self):
        self.nodes += 1
        if time.perf_counter() >= self.deadline:
            raise SearchExpired

    def terminal(self, ply):
        b = self.board
        outcome = b.outcome()
        if outcome is not None:
            if outcome.winner is None:
                return 0
            return MATE - ply if outcome.winner == b.turn else -MATE + ply
        # Match the referee: a draw must exist now, not just be claimable
        # by announcing a possible next move.
        if b.is_fifty_moves() or (b.halfmove_clock >= 8 and b.is_repetition(3)):
            return 0
        if len(b.move_stack) >= 200:
            return 0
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
        if ply >= MAX_PLY:
            return evaluate(b)
        if not checked:
            stand = evaluate(b)
            if stand >= beta:
                return stand
            alpha = max(alpha, stand)
            if remaining <= 0:
                return alpha
        moves = list(b.legal_moves)
        # In check search ALL evasions; a stand-pat score is not legal.
        if not checked:
            moves = [m for m in moves if m.promotion or b.is_capture(m)]
        for move in self.order(moves, None, ply):
            b.push(move)
            try:
                score = -self.quiescence(-beta, -alpha, ply + 1, remaining - 1)
            finally:
                b.pop()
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
        b = self.board
        key = position_key(b)
        moves = self.order(list(b.legal_moves), MOVE_CACHE.get(key), ply)
        checked = b.is_check()
        best, best_move = -INF, None
        color = b.turn
        for index, move in enumerate(moves):
            quiet = not move.promotion and not b.is_capture(move)
            b.push(move)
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
                b.pop()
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
        return best

    def root(self, depth, moves):
        scores = []
        alpha = -INF
        for move in moves:
            self.tick()
            self.board.push(move)
            try:
                score = -self.negamax(depth - 1, -INF, -alpha, 1)
            finally:
                self.board.pop()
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
    # Reserve 20% for timing jitter/cleanup, independently of arena tolerance.
    deadline = started + max(0.0, min(time_limit * 0.80, time_limit - 0.01))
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
        if time.perf_counter() + elapsed * 2.5 >= deadline:
            break
    return best


EVAL_CACHE = {}
RL_WEIGHTS = [0.0, 0.0, 0.0]

def evaluate(board):
    key = (position_key(board),tuple(RL_WEIGHTS))
    cached = EVAL_CACHE.get(key)
    if cached is not None: return cached
    value = _base_eval(board)
    if any(RL_WEIGHTS) and type(board) is chess.Board:
        correction = int(sum(w*f for w,f in zip(RL_WEIGHTS,rl_features(board))))
        value += correction if board.turn else -correction
    if len(EVAL_CACHE) >= 12000: EVAL_CACHE.clear()
    EVAL_CACHE[key] = value
    return value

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


