"""UCI startup and opponent policies shared by play and self-test."""
import os
import random

import chess.engine


def configure_resources(engine):
    values = {}
    for key, target in (("Threads", min(4, os.cpu_count() or 1)), ("Hash", 128)):
        if key in engine.options:
            option = engine.options[key]
            if option.min is not None:
                target = max(option.min, target)
            if option.max is not None:
                target = min(option.max, target)
            values[key] = target
    if values:
        engine.configure(values)


def weak_move(engine, board, seconds, remaining):
    """Sample from the four worst MultiPV lines, scored for the mover."""
    moves = list(board.legal_moves)
    if len(moves) <= 1:
        return moves[0] if moves else None
    budget = min(.15, seconds)
    if remaining is not None:
        budget = min(budget, max(.005, remaining * .1))
    options = {"Skill Level": 20} if "Skill Level" in engine.options else {}
    lines = engine.analyse(board, chess.engine.Limit(depth=2, time=budget),
                           multipv=len(moves), options=options)
    scores = {}
    for line in lines:
        pv = line.get("pv")
        if pv and pv[0] in moves and line.get("score") is not None:
            value = line["score"].pov(board.turn).score(mate_score=100000)
            if value is not None:
                scores[pv[0]] = value
    if len(scores) != len(moves):
        # A partial MultiPV contains mostly *good* moves. Rank the whole
        # position by material and hanging pieces instead of sampling it.
        scores = {move: material_after(board, move) for move in moves}
    return random.choice(sorted(scores, key=scores.get)[:min(4, len(moves)-1)])


def material_after(board, move):
    weights = (0, 100, 320, 330, 500, 900, 0)
    side = board.turn
    board.push(move)
    try:
        if board.is_checkmate():
            return 100000
        return sum((1 if p.color == side else -1) * weights[p.piece_type]
                   - (weights[p.piece_type] if p.color == side
                      and board.is_attacked_by(not side, sq)
                      and not board.is_attacked_by(side, sq) else 0)
                   for sq, p in board.piece_map().items())
    finally:
        board.pop()
