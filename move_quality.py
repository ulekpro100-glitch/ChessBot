"""Evaluate sacrifices in centipawns from the mover's perspective."""
import chess


def sound_sacrifice(before, after, mover):
    if before is None or after is None:
        return False
    if mover == chess.BLACK:
        before, after = -before, -after
    return after >= -50 and before - after <= 50


PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
                chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def is_brilliant_move(board_before, move):
    """Heuristic: a non-pawn piece sacrificed (capturable by a cheaper piece)
    with a check or capture. Eval filter is applied by the caller."""
    piece = board_before.piece_at(move.from_square)
    if piece is None or move not in board_before.legal_moves:
        return False
    if piece.piece_type in (chess.PAWN, chess.KING):
        return False
    after = board_before.copy()
    try:
        after.push(move)
    except Exception:
        return False
    moved = after.piece_at(move.to_square)
    if moved is None:
        return False
    captured = board_before.piece_at(move.to_square)
    if captured and PIECE_VALUES[captured.piece_type] >= PIECE_VALUES[moved.piece_type]:
        return False
    if not any(reply.to_square == move.to_square and
               PIECE_VALUES[after.piece_type_at(reply.from_square)] < PIECE_VALUES[moved.piece_type]
               for reply in after.legal_moves):
        return False
    return after.is_check() or board_before.is_capture(move)
