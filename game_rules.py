"""State-independent chess operations shared by play, import and review."""
import chess
import chess.engine


def position_at(board, index):
    if not 0 <= index <= len(board.move_stack):
        raise IndexError(index)
    result = board.root()
    for move in board.move_stack[:index]:
        result.push(move)
    return result


def move_rows(count, start_ply, index, visible):
    """Yield move number and indices into SANs, even for a black-to-move FEN."""
    offset = start_ply % 2
    pairs = (count + offset + 1) // 2
    current = (index - 1 + offset) // 2
    first = max(0, min(pairs - visible, current - visible // 2))
    for pair in range(first, min(first + visible, pairs)):
        white = 2 * pair - offset
        yield start_ply // 2 + pair + 1, white, white + 1


def undo_count(board, player, floor):
    # Only undo to a real decision by this player, preserving imported moves.
    count = 1 if board.turn != player else 2
    return count if len(board.move_stack) - floor >= count else 0


def game_result(board, player, timeout=None, resigned=False):
    if timeout is not None:
        winner = not timeout
        if board.has_insufficient_material(winner):
            return "Ничья · нет материала для мата", "1/2-1/2"
        reason = "время"
    elif resigned:
        winner, reason = not player, "сдача"
    else:
        outcome = board.outcome()
        if outcome is None:
            raise ValueError("Партия ещё идёт")
        winner = outcome.winner
        if winner is None:
            reason = {
                chess.Termination.STALEMATE: "пат",
                chess.Termination.INSUFFICIENT_MATERIAL: "недостаточно материала",
                chess.Termination.FIVEFOLD_REPETITION: "пятикратное повторение",
                chess.Termination.SEVENTYFIVE_MOVES: "правило 75 ходов",
            }.get(outcome.termination)
            return ("Ничья · " + reason if reason else "Ничья"), "1/2-1/2"
        reason = "мат"
    label = "Победа" if winner == player else "Поражение"
    return f"{label} · {reason}", "1-0" if winner else "0-1"


def candidate_moves(board, avoid_draw):
    """Exclude immediate repetitions/draws without multiplying search time."""
    if not avoid_draw:
        return None
    candidates = []
    for move in list(board.legal_moves):
        board.push(move)
        try:
            if board.is_checkmate() or not (
                board.is_repetition(2) or board.is_fifty_moves()
                or board.is_stalemate() or board.is_insufficient_material()
            ):
                candidates.append(move)
        finally:
            board.pop()
    return candidates or None


def engine_move(engine, board, skill, depth, seconds, avoid_draw, remaining=None):
    if remaining is not None:
        seconds = min(seconds, max(0.01, remaining * 0.15))
    options = {}
    if "Skill Level" in engine.options:
        options["Skill Level"] = skill
    if "Draw Score" in engine.options:
        options["Draw Score"] = avoid_draw
    return engine.play(board, chess.engine.Limit(time=seconds, depth=depth),
                       root_moves=candidate_moves(board, avoid_draw),
                       options=options, info=chess.engine.INFO_SCORE)
