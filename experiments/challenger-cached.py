"""
bot.py -- Chessbot League 2026 (Chess960, python-chess, pure Python).

HOW IT THINKS (read this before the viva!)
------------------------------------------
1. Iterative deepening: search 1 ply, then 2, then 3 ... until the clock says
   stop. The best move of the last finished depth is always available.
2. Negamax alpha-beta with PVS: one function scores a position for the side
   to move; the opponent's score is just the negative. Alpha/beta cut off
   branches that cannot change the final choice.
3. Transposition table (TT): remembers positions already searched (a dict),
   so the same position reached by a different move order is not re-done.
4. Move ordering: TT move, good captures (MVV-LVA), promotions, killer moves,
   history heuristic. Good ordering is what makes alpha-beta fast.
5. Quiescence search: at depth 0 keep playing captures until the position is
   "quiet", so we never stop in the middle of a capture exchange.
6. Pruning/reductions: null-move pruning, late-move reductions (LMR),
   futility + reverse-futility pruning, late-move pruning, check extensions.
7. Static score (centipawns): material + piece-square tables blended between
   middlegame/endgame by game phase, pawn structure (cached), bishop pair,
   rook on open files, king pawn-shield, and a "mop-up" term that drives the
   enemy king to the edge when we are far ahead (so we can really mate).
8. Draw handling: repetition (inside the search and against the game
   history), 50-move rule and the 200-ply limit are all scored as draws,
   with a small contempt so we avoid draws when we are the one doing better.
9. Rule-agnostic: all rules come from python-chess (legal_moves, push, pop,
   outcome, is_variant_end). For the surprise finals there is a small
   per-variant section (search for "VARIANT") that you can adapt in hours.
10. Safety: every failure path still returns a legal move.
"""

import time
import chess

_now = time.perf_counter

# ======================================================================
#  SETTINGS  (the first things to tune)
# ======================================================================
DEBUG = False          # True = let internal errors crash (use while testing)
MAX_PLIES = 200        # game is drawn at 200 half-moves
FIFTY_PLIES = 100      # 50-move rule in half-moves
CONTEMPT = 12          # centipawns: how much we dislike a draw
HARD_FRAC = 0.78       # use at most this fraction of time_limit ...
HARD_SLACK = 0.012     # ... minus this many seconds (safety for overhead)
MAX_DEPTH = 40
TT_MAX = 48000        # transposition-table entries (memory cap!)
PCACHE_MAX = 12000     # pawn-structure cache entries

INF = 10_000_000
MATE = 100_000
MATE_T = MATE - 1000   # scores beyond this mean "forced mate"
PLYMAX = 100           # absolute safety limit on search ply
KMAX = 128             # killer table size


class _Timeout(Exception):
    pass


# ======================================================================
#  SCORING TABLES
#  Tables are written rank 8 first (as on a printed board), from White's
#  point of view; _mk() converts them to python-chess square numbers
#  (a1 = 0 ... h8 = 63) for both colours.
# ======================================================================
_V_MG = (0, 82, 337, 365, 477, 1025, 0)   # pawn knight bishop rook queen king
_V_EG = (0, 94, 281, 297, 512, 936, 0)

_PAWN_MG = (
    0, 0, 0, 0, 0, 0, 0, 0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5, 5, 10, 25, 25, 10, 5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, -5, -10, 0, 0, -10, -5, 5,
    5, 10, 10, -20, -20, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0)
_PAWN_EG = (
    0, 0, 0, 0, 0, 0, 0, 0,
    90, 90, 90, 90, 90, 90, 90, 90,
    55, 55, 55, 55, 55, 55, 55, 55,
    32, 32, 32, 32, 32, 32, 32, 32,
    18, 18, 18, 18, 18, 18, 18, 18,
    8, 8, 8, 8, 8, 8, 8, 8,
    4, 4, 4, 4, 4, 4, 4, 4,
    0, 0, 0, 0, 0, 0, 0, 0)
_KNIGHT = (
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50)
_BISHOP = (
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20)
_ROOK = (
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, 10, 10, 10, 10, 5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    0, 0, 0, 0, 0, 0, 0, 0)
_QUEEN = (
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20)
_KING_MG = (
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    20, 20, 0, 0, 0, 0, 20, 20,
    20, 30, 10, 0, 0, 10, 30, 20)
_KING_EG = (
    -50, -40, -30, -20, -20, -30, -40, -50,
    -30, -20, -10, 0, 0, -10, -20, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -30, 0, 0, 0, 0, -30, -30,
    -50, -30, -30, -30, -30, -30, -30, -50)


def _mk(raw_mg, raw_eg, v_mg, v_eg):
    mgw = [0] * 64
    mgb = [0] * 64
    egw = [0] * 64
    egb = [0] * 64
    for sq in range(64):
        r = sq >> 3
        f = sq & 7
        iw = (7 - r) * 8 + f      # index for a white piece
        ib = r * 8 + f            # mirrored index for a black piece
        mgw[sq] = v_mg + raw_mg[iw]
        mgb[sq] = v_mg + raw_mg[ib]
        egw[sq] = v_eg + raw_eg[iw]
        egb[sq] = v_eg + raw_eg[ib]
    return tuple(mgw), tuple(egw), tuple(mgb), tuple(egb)


_RAW = (
    (1, _PAWN_MG, _PAWN_EG), (2, _KNIGHT, _KNIGHT), (3, _BISHOP, _BISHOP),
    (4, _ROOK, _ROOK), (5, _QUEEN, _QUEEN), (6, _KING_MG, _KING_EG))
_TAB = []
for _pt, _rm, _re in _RAW:
    _a, _b_, _c, _d = _mk(_rm, _re, _V_MG[_pt], _V_EG[_pt])
    _TAB.append((_pt, _a, _b_, _c, _d))     # (type, mgW, egW, mgB, egB)
_TAB = tuple(_TAB)

_FILE = tuple(sum(1 << (r * 8 + f) for r in range(8)) for f in range(8))
_ADJ = tuple(
    (_FILE[f - 1] if f > 0 else 0) | (_FILE[f + 1] if f < 7 else 0)
    for f in range(8))


def _build_masks():
    pw = []
    pb = []
    sw = []
    sb = []
    for s in range(64):
        f = s & 7
        r = s >> 3
        m = 0
        for rr in range(r + 1, 8):
            for ff in (f - 1, f, f + 1):
                if 0 <= ff < 8:
                    m |= 1 << (rr * 8 + ff)
        pw.append(m)
        m = 0
        for rr in range(0, r):
            for ff in (f - 1, f, f + 1):
                if 0 <= ff < 8:
                    m |= 1 << (rr * 8 + ff)
        pb.append(m)
        m = 0                      # king pawn shield (2 ranks in front)
        for rr in (r + 1, r + 2):
            for ff in (f - 1, f, f + 1):
                if 0 <= ff < 8 and rr < 8:
                    m |= 1 << (rr * 8 + ff)
        sw.append(m)
        m = 0
        for rr in (r - 1, r - 2):
            for ff in (f - 1, f, f + 1):
                if 0 <= ff < 8 and rr >= 0:
                    m |= 1 << (rr * 8 + ff)
        sb.append(m)
    return tuple(pw), tuple(pb), tuple(sw), tuple(sb)


_PASSED_W, _PASSED_B, _SHIELD_W, _SHIELD_B = _build_masks()

# distance of a square from the centre (0..6) -- used for mop-up / KOTH
_CMD = tuple(
    min(abs((s & 7) - 3), abs((s & 7) - 4)) +
    min(abs((s >> 3) - 3), abs((s >> 3) - 4)) for s in range(64))

_PASS_MG = (0, 2, 5, 10, 20, 38, 62, 0)      # by rank from own side
_PASS_EG = (0, 8, 14, 26, 48, 82, 130, 0)

# piece values used for move ordering / pruning (index = piece type)
_VAL = (0, 100, 320, 330, 500, 900, 0)

_PCACHE = {}


def _pawn_side(own, opp, white):
    mg = 0
    eg = 0
    for f in range(8):
        n = (own & _FILE[f]).bit_count()
        if n:
            if n > 1:                       # doubled pawns
                mg -= 8 * (n - 1)
                eg -= 16 * (n - 1)
            if not (own & _ADJ[f]):         # isolated pawns
                mg -= 10 * n
                eg -= 14 * n
    masks = _PASSED_W if white else _PASSED_B
    bb = own
    while bb:
        low = bb & -bb
        s = low.bit_length() - 1
        bb ^= low
        if not (masks[s] & opp):            # passed pawn
            rr = (s >> 3) if white else 7 - (s >> 3)
            mg += _PASS_MG[rr]
            eg += _PASS_EG[rr]
    return mg, eg


def _pawn_terms(wp, bp):
    key = (wp << 64) | bp
    r = _PCACHE.get(key)
    if r is None:
        a = _pawn_side(wp, bp, True)
        b = _pawn_side(bp, wp, False)
        r = (a[0] - b[0], a[1] - b[1])
        if len(_PCACHE) >= PCACHE_MAX: _PCACHE.clear()
        _PCACHE[key] = r
    return r


def _base_white(b):
    """Static score in centipawns from WHITE's point of view."""
    ow = b.occupied_co[True]
    ob = b.occupied_co[False]
    if (ow | ob).bit_count() <= 4 and b.is_insufficient_material():
        return 0
    P = b.pawns
    N = b.knights
    B = b.bishops
    R = b.rooks
    Q = b.queens
    K = b.kings
    pcs = (None, P, N, B, R, Q, K)
    mg = 0
    eg = 0
    for pt, tmw, tew, tmb, teb in _TAB:
        pb = pcs[pt]
        bb = pb & ow
        while bb:
            low = bb & -bb
            s = low.bit_length() - 1
            bb ^= low
            mg += tmw[s]
            eg += tew[s]
        bb = pb & ob
        while bb:
            low = bb & -bb
            s = low.bit_length() - 1
            bb ^= low
            mg -= tmb[s]
            eg -= teb[s]

    wp = P & ow
    bp = P & ob
    pm, pe = _pawn_terms(wp, bp)
    mg += pm
    eg += pe

    if (B & ow).bit_count() >= 2:           # bishop pair
        mg += 28
        eg += 48
    if (B & ob).bit_count() >= 2:
        mg -= 28
        eg -= 48

    bb = R & ow                              # rooks on open files
    while bb:
        low = bb & -bb
        s = low.bit_length() - 1
        bb ^= low
        fm = _FILE[s & 7]
        if not (P & fm):
            mg += 16
            eg += 8
        elif not (wp & fm):
            mg += 8
            eg += 5
    bb = R & ob
    while bb:
        low = bb & -bb
        s = low.bit_length() - 1
        bb ^= low
        fm = _FILE[s & 7]
        if not (P & fm):
            mg -= 16
            eg -= 8
        elif not (bp & fm):
            mg -= 8
            eg -= 5

    kw = K & ow
    kb = K & ob
    if kw:                                   # king pawn shield (middlegame)
        n = (_SHIELD_W[kw.bit_length() - 1] & wp).bit_count()
        mg += 8 * (n if n < 3 else 3)
    if kb:
        n = (_SHIELD_B[kb.bit_length() - 1] & bp).bit_count()
        mg -= 8 * (n if n < 3 else 3)

    ph = (N | B).bit_count() + 2 * R.bit_count() + 4 * Q.bit_count()
    if ph > 24:
        ph = 24
    score = (mg * ph + eg * (24 - ph)) // 24

    # mop-up: when far ahead in an endgame, herd the enemy king to the edge
    if kw and kb and ph <= 12:
        mw = 3 * ((N | B) & ow).bit_count() + 5 * (R & ow).bit_count() \
            + 9 * (Q & ow).bit_count()
        mb = 3 * ((N | B) & ob).bit_count() + 5 * (R & ob).bit_count() \
            + 9 * (Q & ob).bit_count()
        diff = (mw + wp.bit_count()) - (mb + bp.bit_count())
        if diff >= 3 and mw >= 5:
            ks = kw.bit_length() - 1
            es = kb.bit_length() - 1
            dist = abs((ks & 7) - (es & 7)) + abs((ks >> 3) - (es >> 3))
            score += 10 * _CMD[es] + 4 * (14 - dist)
        elif diff <= -3 and mb >= 5:
            ks = kb.bit_length() - 1
            es = kw.bit_length() - 1
            dist = abs((ks & 7) - (es & 7)) + abs((ks >> 3) - (es >> 3))
            score -= 10 * _CMD[es] + 4 * (14 - dist)
    return score


def _static(b):
    """Static score from the point of view of the side to move."""
    s = _std_white(b)
    return (s if b.turn else -s) + 8        # +8 = small tempo bonus


# ----------------------------------------------------------------------
#  VARIANT support (for the surprise rule change in the finals)
#  python-chess implements several rule sets as board subclasses; the
#  referee will most likely hand us one of them. Everything else in this
#  file asks python-chess for the rules, only the *scoring* needs hints.
# ----------------------------------------------------------------------
_CHK = (0, 90, 260, 100000)           # value of checks already given (3check)
_AV = (0, 100, 300, 300, 500, 800, 300)


def _anti_white(b):
    # antichess: you WIN by losing all your pieces -> material counts negatively
    ow = b.occupied_co[True]
    ob = b.occupied_co[False]
    s = 0
    for pt, pbb in ((1, b.pawns), (2, b.knights), (3, b.bishops),
                    (4, b.rooks), (5, b.queens), (6, b.kings)):
        s += _AV[pt] * ((pbb & ow).bit_count() - (pbb & ob).bit_count())
    return -s


def _vadj(b, name):
    ow = b.occupied_co[True]
    ob = b.occupied_co[False]
    kw = b.kings & ow
    kb = b.kings & ob
    if name == 'kingofthehill':
        a = 0
        if kw:
            a += 10 * (6 - _CMD[kw.bit_length() - 1])
        if kb:
            a -= 10 * (6 - _CMD[kb.bit_length() - 1])
        return a
    if name == '3check':
        rc = b.remaining_checks
        tw = 3 - rc[True]
        tb = 3 - rc[False]
        tw = 0 if tw < 0 else (3 if tw > 3 else tw)
        tb = 0 if tb < 0 else (3 if tb > 3 else tb)
        return _CHK[tw] - _CHK[tb]
    if name == 'racingkings':
        a = 0
        if kw:
            a += 70 * ((kw.bit_length() - 1) >> 3)
        if kb:
            a -= 70 * ((kb.bit_length() - 1) >> 3)
        return a
    if name == 'crazyhouse':
        a = 0
        for pt in range(1, 6):
            a += (_VAL[pt] * 85 // 100) * (
                b.pockets[True].count(pt) - b.pockets[False].count(pt))
        return a
    return 0


def _static_variant(b):
    name = _VNAME
    if name == 'antichess':
        s = _anti_white(b)
    else:
        s = _std_white(b)
        try:
            s += _vadj(b, name)
        except Exception:
            if DEBUG:
                raise
    return (s if b.turn else -s) + 8


# ======================================================================
#  SEARCH STATE (module-level globals: fast, and they persist all game)
# ======================================================================
_tt = {}
_hist = [[0] * 4096, [0] * 4096]
_killers = [[None, None] for _ in range(KMAX)]
_NOKILL = [None, None]
_NULL = chess.Move.null()

_b = None              # working copy of the board
_rep = set()           # keys of positions on the current path + game history
_deadline = 0.0
_nodes = 0
_root_ply = 0
_root_best = None
_ext_limit = 8
_VAR = False           # board is not a plain chess.Board
_VNAME = 'chess'
_FASTCAP = True
_PRUNE = True
_NULLOK = True
_SF = _static


def _key_fast(b):
    return hash((b.pawns, b.knights, b.bishops, b.rooks, b.queens, b.kings,
                 b.occupied_co[True], b.occupied_co[False], b.turn,
                 b.castling_rights, b.ep_square))


def _key_slow(b):
    try:
        return hash(b._transposition_key())     # includes variant state
    except AttributeError:
        return _key_fast(b)


_KEY = _key_fast


def _draw(ply):
    # a draw is slightly bad for the side that is "us" (root side)
    return -CONTEMPT if (ply & 1) == 0 else CONTEMPT


def _terminal(b, ply):
    """Score a position that is over (no legal moves / variant end)."""
    o = b.outcome()
    if o is None or o.winner is None:
        return _draw(ply)
    if o.winner == b.turn:
        return MATE - ply
    return -(MATE - ply)


def _first(x):
    return x[0]


# ======================================================================
#  MOVE ORDERING
# ======================================================================
def _order(b, moves, tt_move, ply):
    turn = b.turn
    them = b.occupied_co[not turn]
    ep = b.ep_square
    pawns = b.pawns
    kl = _killers[ply] if ply < KMAX else _NOKILL
    k1 = kl[0]
    k2 = kl[1]
    hist = _hist[turn]
    out = []
    for m in moves:
        to = m.to_square
        fr = m.from_square
        q = False
        if m == tt_move:
            s = 30_000_000
        elif (them >> to) & 1:
            v = b.piece_type_at(to) or 1
            a = b.piece_type_at(fr) or 1
            if m.promotion:
                s = 2_500_000 + 10 * v - a + m.promotion
            elif _VAL[a] > _VAL[v] + 40 and b.is_attacked_by(not turn, to):
                s = 400_000 + 10 * v - a            # probably a losing capture
            else:
                s = 2_000_000 + 10 * v - a          # MVV-LVA
        elif m.promotion:
            s = (1_900_000 if m.promotion == 5 else 50_000) + m.promotion
        elif to == ep and (pawns >> fr) & 1:
            s = 2_000_000 + 9                       # en passant
        else:
            q = True
            if m == k1:
                s = 1_000_000
            elif m == k2:
                s = 900_000
            else:
                s = hist[(fr << 6) | to]
        out.append((s, m, q))
    out.sort(key=_first, reverse=True)
    return out


# ======================================================================
#  QUIESCENCE SEARCH
# ======================================================================
def _qs(alpha, beta, ply, qd):
    global _nodes
    _nodes += 1
    if not (_nodes & 31) and _now() > _deadline:
        raise _Timeout()
    b = _b
    if _VAR and b.is_variant_end():
        return _terminal(b, ply)
    in_check = b.is_check()
    if ply >= PLYMAX:
        return _terminal(b,ply) if b.is_checkmate() else _SF(b)
    if b.is_stalemate() or b.is_insufficient_material(): return _draw(ply)
    if in_check:
        moves = list(b.legal_moves)
        if not moves:
            return _terminal(b, ply)
        stand = -INF
        best = -INF
    else:
        stand = _SF(b)
        if stand >= beta:
            return stand
        if ply >= PLYMAX:
            return stand
        if stand > alpha:
            alpha = stand
        best = stand
        if _FASTCAP:
            moves = list(b.generate_legal_captures())
            turn = b.turn
            p7 = b.pawns & b.occupied_co[turn] & (
                chess.BB_RANK_7 if turn else chess.BB_RANK_2)
            if p7:
                for m in b.generate_legal_moves(
                        p7, chess.BB_RANK_8 if turn else chess.BB_RANK_1):
                    if m.promotion == 5 and m not in moves:
                        moves.append(m)
        else:
            moves = [m for m in b.legal_moves
                     if b.is_capture(m) or m.promotion]
        if not moves:
            return stand

    turn = b.turn
    them = b.occupied_co[not turn]
    scored = []
    for m in moves:
        to = m.to_square
        v = b.piece_type_at(to) if (them >> to) & 1 else None
        if v is None:
            v = 1 if (b.ep_square == to and (b.pawns >> m.from_square) & 1) \
                else 0
        a = b.piece_type_at(m.from_square) or 1
        s = 10 * v - a
        if m.promotion:
            s += 800
        scored.append((s, m, v, a))
    scored.sort(key=_first, reverse=True)

    for s, m, v, a in scored:
        if not in_check and not m.promotion:
            if stand + _VAL[v] + 150 <= alpha:          # delta pruning
                continue
            if _VAL[a] > _VAL[v] + 40 and b.is_attacked_by(not turn,
                                                           m.to_square):
                continue                                # losing capture
        b.push(m)
        score = -_qs(-beta, -alpha, ply + 1, qd + 1)
        b.pop()
        if score > best:
            best = score
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    break
    return best


# ======================================================================
#  MAIN SEARCH
# ======================================================================
def _search(depth, alpha, beta, ply, do_null):
    """Wrapper: repetition detection around the real search."""
    b = _b
    tk = _KEY(b)
    if tk in _rep:
        return _draw(ply)
    _rep.add(tk)
    try:
        return _inner(depth, alpha, beta, ply, do_null, tk)
    finally:
        _rep.discard(tk)


def _inner(depth, alpha, beta, ply, do_null, tk):
    global _nodes
    b = _b
    _nodes += 1
    if not (_nodes & 31) and _now() > _deadline:
        raise _Timeout()
    if _VAR and b.is_variant_end():
        return _terminal(b, ply)
    in_check = b.is_check()
    if b.halfmove_clock >= FIFTY_PLIES and not in_check:
        return _draw(ply)
    if _root_ply + ply >= MAX_PLIES:
        return _draw(ply)
    if depth <= 0:
        return _qs(alpha, beta, ply, 0)
    if ply >= PLYMAX:
        return _SF(b)

    pv = beta - alpha > 1
    alpha0 = alpha

    # ---- transposition table ----
    tt_move = None
    ent = _tt.get(tk)
    if ent is not None:
        ed, ef, es, tt_move = ent
        if ed >= depth:
            if es > MATE_T:
                es -= ply
            elif es < -MATE_T:
                es += ply
            if ef == 0:
                return es
            if ef == 1:
                if es >= beta:
                    return es
            elif es <= alpha:
                return es

    # ---- static pruning (non-PV, not in check) ----
    static = None
    if not in_check and not pv and -MATE_T < beta < MATE_T:
        static = _SF(b)
        if _PRUNE:
            if depth <= 3 and static - 120 * depth >= beta:
                return static - 120 * depth             # reverse futility
            if (_NULLOK and do_null and depth >= 3 and static >= beta and
                    (b.occupied_co[b.turn] & ~(b.pawns | b.kings))):
                r = 3 if depth >= 6 else 2
                b.push(_NULL)
                sc = -_search(depth - 1 - r, -beta, -beta + 1, ply + 1, False)
                b.pop()
                if sc >= beta:                          # null-move cutoff
                    return beta if sc >= MATE_T else sc

    moves = list(b.legal_moves)
    if not moves:
        return _terminal(b, ply)
    ordered = _order(b, moves, tt_move, ply)

    futile = (_PRUNE and static is not None and depth <= 2 and
              static + (140 if depth == 1 else 260) <= alpha)
    lmp = 6 + 4 * depth
    turn = b.turn
    best = -INF
    best_m = None
    i = 0
    for s, m, q in ordered:
        b.push(m)
        gc = b.is_check()
        if q and i > 0 and not gc and not in_check and static is not None \
                and _PRUNE:
            # futility pruning / late-move pruning of quiet moves
            if futile or (depth <= 3 and i >= lmp):
                b.pop()
                i += 1
                continue
        nd = depth - 1
        if gc and ply < _ext_limit:
            nd += 1                                      # check extension
        if i == 0:
            sc = -_search(nd, -beta, -alpha, ply + 1, True)
        else:
            red = 0
            if depth >= 3 and i >= 3 and q and not gc and not in_check:
                red = 1 if i < 8 else 2                  # late-move reduction
            sc = -_search(nd - red, -alpha - 1, -alpha, ply + 1, True)
            if red and sc > alpha:
                sc = -_search(nd, -alpha - 1, -alpha, ply + 1, True)
            if alpha < sc < beta:
                sc = -_search(nd, -beta, -alpha, ply + 1, True)
        b.pop()
        i += 1
        if sc > best:
            best = sc
            best_m = m
            if sc > alpha:
                alpha = sc
                if alpha >= beta:
                    if q:                                # remember good quiet move
                        kl = _killers[ply] if ply < KMAX else _NOKILL
                        if kl[0] != m:
                            kl[1] = kl[0]
                            kl[0] = m
                        h = _hist[turn]
                        idx = (m.from_square << 6) | m.to_square
                        v = h[idx] + depth * depth
                        h[idx] = v if v < 400_000 else 400_000
                    break

    if best <= alpha0:
        flag = 2
    elif best >= beta:
        flag = 1
    else:
        flag = 0
    st = best
    if st > MATE_T:
        st += ply
    elif st < -MATE_T:
        st -= ply
    if len(_tt) >= TT_MAX: _tt.clear()
    _tt[tk] = (depth, flag, st, best_m)
    return best


def _root(depth, root_moves):
    global _root_best
    b = _b
    alpha = -INF
    beta = INF
    best_score = -INF
    i = 0
    for m in root_moves:
        b.push(m)
        nd = depth - 1 + (1 if b.is_check() else 0)
        if i == 0:
            sc = -_search(nd, -beta, -alpha, 1, True)
        else:
            sc = -_search(nd, -alpha - 1, -alpha, 1, True)
            if sc > alpha:
                sc = -_search(nd, -beta, -alpha, 1, True)
        b.pop()
        i += 1
        if sc > best_score:
            best_score = sc
            _root_best = m
            if sc > alpha:
                alpha = sc
    return best_score


# ======================================================================
#  DRIVER
# ======================================================================
def _setup_variant(board):
    global _VAR, _VNAME, _FASTCAP, _PRUNE, _NULLOK, _SF, _KEY
    _VAR = type(board) is not chess.Board
    try:
        name = board.uci_variant
    except AttributeError:
        name = 'chess'
    _VNAME = name
    _FASTCAP = not _VAR
    if not _VAR and name == 'chess':
        # ordinary Chess960 (rounds 1 and 2): the fast path
        _SF = _static
        _KEY = _key_fast
        _PRUNE = True
        _NULLOK = True
    else:
        # some other rule set: ask python-chess for everything, and only
        # use the risky pruning tricks where they are known to be safe
        _SF = _static_variant
        _KEY = _key_slow
        _PRUNE = name in ('kingofthehill', '3check', 'horde')
        _NULLOK = _PRUNE


def _build_rep(board):
    hb = board.copy()
    keys = {_KEY(hb)}
    n = min(len(hb.move_stack), hb.halfmove_clock)
    for _ in range(n):
        hb.pop()
        keys.add(_KEY(hb))
    return keys


def _quick_pick(board, legal):
    """Cheap fallback: best capture/promotion, else first legal move."""
    best = legal[0]
    bs = -1
    for m in legal:
        s = 0
        try:
            if board.is_capture(m):
                v = board.piece_type_at(m.to_square) or 1
                s = 10 * v
            if m.promotion:
                s += 50
        except Exception:
            s = 0
        if s > bs:
            bs = s
            best = m
    return best


def _think(board, time_limit, t0):
    global _b, _rep, _deadline, _nodes, _root_ply, _root_best, _ext_limit
    global _killers, _hist
    legal = list(board.legal_moves)
    if not legal:
        return None
    if len(legal) == 1 or time_limit <= 0.005:
        return legal[0]

    best = _quick_pick(board, legal)
    _setup_variant(board)
    hard = time_limit * HARD_FRAC - HARD_SLACK
    if hard < 0.01:
        hard = 0.01
    _deadline = t0 + hard

    _b = board.copy(stack=False)
    _rep = _build_rep(board)
    _root_ply = len(board.move_stack)
    _nodes = 0
    _killers = [[None, None] for _ in range(KMAX)]
    _hist = [[x >> 1 for x in _hist[0]], [x >> 1 for x in _hist[1]]]
    if len(_tt) > TT_MAX:
        _tt.clear()
    if len(_PCACHE) > PCACHE_MAX:
        _PCACHE.clear()

    ordered = _order(_b, legal, None, 0)
    root_moves = [m for (s, m, q) in ordered]
    best = root_moves[0]
    try:
        for depth in range(1, MAX_DEPTH + 1):
            _ext_limit = 2 * depth + 2
            _root_best = None
            sc = _root(depth, root_moves)
            if _root_best is not None:
                best = _root_best
                root_moves.remove(best)
                root_moves.insert(0, best)
            if sc > MATE_T:
                break                                    # forced mate found
            if _now() > _deadline:
                break
    except _Timeout:
        if _root_best is not None:
            best = _root_best
    except Exception:
        if DEBUG:
            raise
    return best


def get_move(board, time_limit):
    t0 = _now()
    try:
        mv = _think(board, time_limit, t0)
        if mv is not None and mv in board.legal_moves:
            return mv
    except Exception:
        if DEBUG:
            raise
    # fallback: never lose on a crash
    legal = list(board.legal_moves)
    return _quick_pick(board, legal)


# Experimental offline learner hook. Neutral weights preserve the tested policy.
RL_WEIGHTS = [0.0, 0.0, 0.0]
_EVAL_CACHE = {}

def _std_white(b):
    key = (_key_fast(b),tuple(RL_WEIGHTS))
    cached = _EVAL_CACHE.get(key)
    if cached is not None: return cached
    value = _base_white(b)
    if any(RL_WEIGHTS) and type(b) is chess.Board:
        value += int(sum(w*f for w,f in zip(RL_WEIGHTS,rl_features(b))))
    if len(_EVAL_CACHE) >= 12000: _EVAL_CACHE.clear()
    _EVAL_CACHE[key] = value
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


