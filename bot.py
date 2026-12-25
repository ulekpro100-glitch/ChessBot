"""ChessBot PRO - pygame chess GUI with Stockfish, review and training tools."""
import array
import datetime
import io
import math
import os
import random
import re
import shutil
import subprocess
import sys
import lobby
import artwork
from game_rules import engine_move, game_result, move_rows, position_at, undo_count
import threading
import time

import chess
import chess.engine
import chess.pgn
import pygame

from settings_store import (
    BASE_DIR,
    MITTENS,
    adaptive_stats,
    custom_opponent,
    load_opponents,
    load_settings,
    save_settings,
)
from settings_ui import SettingsPanel, BOARD_THEMES
from ui_widgets import (
    ScaledText,
    draw_button,
    draw_fitted_text,
    fit_text,
    get_font,
    set_ui_scale,
)

# --- Window / board geometry ---
VERSION = "1.0.10"
GAME_SIZE = 900
BOARD_SIZE = 900
SIDEBAR_X = BOARD_SIZE
SIDEBAR_W = 350
WIDTH = BOARD_SIZE + SIDEBAR_W
REVIEW_WIDTH = WIDTH
HEIGHT = 900
SQ_SIZE = BOARD_SIZE // 8
SIDEBAR_OX = 25
BOARD_X = 0
UI_SCALE = 1.0
CTRL_MODS = pygame.KMOD_CTRL | pygame.KMOD_META


MIN_BOARD_SIZE = 600
MIN_SIDEBAR_W = 350


def set_board_size(size):
    """Move board/sidebar divider; board grows to HEIGHT, sidebar can shrink."""
    global BOARD_SIZE, SQ_SIZE, SIDEBAR_X, SIDEBAR_W, REVIEW_WIDTH, SIDEBAR_OX, BOARD_X
    max_x = WIDTH - MIN_SIDEBAR_W
    BOARD_X = 0
    x = max(MIN_BOARD_SIZE, min(max_x, int(size)))
    BOARD_SIZE = min(HEIGHT, x)
    SQ_SIZE = BOARD_SIZE // 8
    SIDEBAR_X = x
    SIDEBAR_W = WIDTH - x
    REVIEW_WIDTH = WIDTH
    SIDEBAR_OX = 25


def set_board_offset(collapsed):
    """Center the board horizontally when the report panel is hidden."""
    global BOARD_X
    BOARD_X = (WIDTH - BOARD_SIZE) // 2 if collapsed else 0


def set_layout(logical_width, scale):
    """Set logical layout size and native pixel scale factor."""
    global WIDTH, REVIEW_WIDTH, SIDEBAR_W, SIDEBAR_OX, UI_SCALE
    UI_SCALE = float(scale) if scale and scale > 0 else 1.0
    WIDTH = int(logical_width)
    set_board_size(min(HEIGHT, WIDTH - MIN_SIDEBAR_W))
    REVIEW_WIDTH = WIDTH
    set_ui_scale(UI_SCALE)


def make_layer(width, height):
    """Create a native-resolution transparent layer addressed in logical coords."""
    return pygame.Surface(
        (max(1, int(round(width * UI_SCALE))), max(1, int(round(height * UI_SCALE)))),
        pygame.SRCALPHA,
    )


class Viewport:
    """Native-resolution screen addressed with logical UI coordinates."""
    __slots__ = ("raw", "board_cache", "sidebar_cache")

    def __init__(self, raw):
        self.raw = raw
        self.board_cache = self.sidebar_cache = (None, None)

    def blit(self, source, dest, *args, **kwargs):
        if isinstance(dest, pygame.Rect):
            dest = (dest.x, dest.y)
        scaled_dest = (int(round(dest[0] * UI_SCALE)), int(round(dest[1] * UI_SCALE)))
        raw_source = source.raw if isinstance(source, ScaledText) else source
        return self.raw.blit(raw_source, scaled_dest, *args, **kwargs)

    def fill(self, color, rect=None, special_flags=0):
        if rect is None:
            return self.raw.fill(color, special_flags=special_flags)
        if isinstance(rect, pygame.Rect):
            rect = (rect.x, rect.y, rect.width, rect.height)
        scaled = tuple(int(round(v * UI_SCALE)) for v in rect)
        return self.raw.fill(color, scaled, special_flags)

    def get_width(self):
        return WIDTH

    def get_height(self):
        return HEIGHT

    def get_rect(self):
        return pygame.Rect(0, 0, WIDTH, HEIGHT)


def _scale_point(point):
    return (int(round(point[0] * UI_SCALE)), int(round(point[1] * UI_SCALE)))


def _scale_rect_value(rect):
    rect = pygame.Rect(rect)
    x, y = _scale_point(rect.topleft)
    right, bottom = _scale_point(rect.bottomright)
    return pygame.Rect(x, y, max(1, right - x), max(1, bottom - y))


def _scale_width(width):
    try:
        value = int(width)
    except Exception:
        return width
    return 0 if value == 0 else max(1, int(round(value * UI_SCALE)))


def install_scaled_draw():
    """Patch pygame.draw calls to accept logical coordinates on native surfaces."""
    if getattr(pygame.draw, "_chessbot_scaled", False):
        return
    orig_rect = pygame.draw.rect
    orig_circle = pygame.draw.circle
    orig_line = pygame.draw.line
    orig_lines = pygame.draw.lines
    orig_polygon = pygame.draw.polygon

    def unwrap(surface):
        return surface.raw if isinstance(surface, Viewport) else surface

    def rect(surface, color, rect_value, width=0, border_radius=0, **kwargs):
        scaled_rect = _scale_rect_value(rect_value) if UI_SCALE != 1.0 else pygame.Rect(rect_value)
        radius = int(border_radius) if isinstance(border_radius, (int, float)) else border_radius
        if isinstance(radius, (int, float)) and radius > 0 and UI_SCALE != 1.0:
            radius = max(1, int(round(radius * UI_SCALE)))
        return orig_rect(unwrap(surface), color, scaled_rect, _scale_width(width), radius, **kwargs)

    def circle(surface, color, center, radius_value, width=0, **kwargs):
        if UI_SCALE != 1.0:
            center = _scale_point(center)
            radius_value = max(1, int(round(radius_value * UI_SCALE)))
        return orig_circle(unwrap(surface), color, center, radius_value, _scale_width(width), **kwargs)

    def line(surface, color, start_pos, end_pos, width=1, **kwargs):
        if UI_SCALE != 1.0:
            start_pos = _scale_point(start_pos)
            end_pos = _scale_point(end_pos)
        return orig_line(unwrap(surface), color, start_pos, end_pos, _scale_width(width), **kwargs)

    def lines(surface, color, closed, points, width=1, **kwargs):
        if UI_SCALE != 1.0:
            points = [_scale_point(p) for p in points]
        return orig_lines(unwrap(surface), color, closed, points, _scale_width(width), **kwargs)

    def polygon(surface, color, points, width=0, **kwargs):
        if UI_SCALE != 1.0:
            points = [_scale_point(p) for p in points]
        return orig_polygon(unwrap(surface), color, points, _scale_width(width), **kwargs)

    pygame.draw.rect = rect
    pygame.draw.circle = circle
    pygame.draw.line = line
    pygame.draw.lines = lines
    pygame.draw.polygon = polygon
    pygame.draw._chessbot_scaled = True

# --- Colors ---
WHITE_SQ = (230, 233, 213)
BLACK_SQ = (101, 146, 137)
HIGHLIGHT = (186, 202, 68)
CHECK_SQ = (205, 80, 70)
TEXT_COLOR = (255, 255, 255)
BG_COLOR = lobby.BG
SIDEBAR_COLOR = lobby.PANEL
CARD_COLOR = (52, 52, 58)
BTN_COLOR = (70, 70, 70)
BTN_HOVER = (100, 100, 100)
BTN_TEXT = (255, 255, 255)
AUTO_COLOR = (255, 100, 50)
RED_BTN = (137, 55, 74)
RED_BTN_HOVER = (176, 67, 87)
GREEN_BTN = (26, 117, 101)
GREEN_BTN_HOVER = (36, 138, 113)
BLUE_BTN = (60, 100, 180)
BLUE_BTN_HOVER = (80, 130, 220)
ORANGE_BTN = (160, 115, 40)
ORANGE_BTN_HOVER = (205, 150, 60)
TEAL_BTN = (45, 130, 120)
TEAL_BTN_HOVER = (65, 175, 160)
PURPLE_BTN = (95, 55, 135)
PURPLE_BTN_HOVER = (135, 85, 185)
DARK_RED_BTN = (140, 25, 25)
DARK_RED_BTN_HOVER = (190, 45, 45)
TIMER_BG = (45, 45, 45)
TIMER_TEXT = (255, 255, 255)
TIMER_RED = (255, 80, 80)

ANN_BRILLIANT = (100, 255, 255)
ANN_GREAT = (100, 200, 255)
ANN_INACCURACY = (255, 255, 100)
ANN_MISTAKE = (255, 150, 50)
ANN_BLUNDER = (255, 100, 100)

ANN_COLORS = {"!!": ANN_BRILLIANT, "!": ANN_GREAT, "?!": ANN_INACCURACY,
              "?": ANN_MISTAKE, "??": ANN_BLUNDER}

TIME_OPTIONS = [
    {"name": "Без таймера", "seconds": 0, "inc": 0},
    {"name": "Пуля 1+0", "seconds": 60, "inc": 0},
    {"name": "Пуля 2+1", "seconds": 120, "inc": 1},
    {"name": "Блиц 3+2", "seconds": 180, "inc": 2},
    {"name": "Блиц 5+3", "seconds": 300, "inc": 3},
    {"name": "Рапид 10+5", "seconds": 600, "inc": 5},
]

# Shared state read by background threads.
bot_result = {"done": False, "move": None, "score": None, "gen": 0}
white_bot_result = {"done": False, "move": None, "gen": 0}
eval_result = {"done": False, "score": None, "gen": 0}
hint_result = {"done": False, "move": None, "score": None, "gen": 0,
               "expires": 0, "shown": False}
review_result = {"done": False, "score": None, "best_move": None,
                 "index": -1, "gen": 0}
analysis_state = {
    "running": False, "done": False, "progress": 0,
    "annotations": {}, "blunders": [], "evals": [],
    "accuracy": {"white": None, "black": None},
    "token": 0, "cancel": False,
}
engine_lock = threading.Lock()
audio_ready = False
SOUNDS = {}


# ---------------------------------------------------------------------------
# Pure helpers (also unit-tested)
# ---------------------------------------------------------------------------
def format_time(seconds):
    if seconds is None:
        return "--:--"
    if seconds < 0:
        seconds = 0
    if seconds > 5999:
        return "--:--"
    seconds = math.ceil(seconds)
    return f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"


def format_eval(score):
    if score is None:
        return "—"
    if abs(score) > 9000:
        distance = 10000 - abs(score)
        return ("+" if score > 0 else "−") + f"M{distance}" if distance > 0 else "МАТ"
    if score == 0:
        return "0.00"
    return f"{score / 100:+.2f}"


def sel_color(score):
    if score is None:
        return (200, 200, 200)
    if abs(score) > 9000:
        return (100, 255, 100) if score > 0 else (255, 100, 100)
    if score > 50:
        return (100, 255, 100)
    if score < -50:
        return (255, 100, 100)
    return (235, 235, 235)


def clamp_elo(elo):
    return max(100, min(1500, int(elo)))


def win_prob(score):
    if score is None:
        return 0.5
    if score > 9000:
        return 1.0
    if score < -9000:
        return 0.0
    return 1.0 / (1.0 + 10.0 ** (-score / 400.0))


def move_accuracy(loss):
    return 100.0 * max(0.0, 1.0 - max(0.0, float(loss)) / 500.0)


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


def compute_analysis(evals, turns):
    """Build move annotations and accuracy from white-POV evals and mover colors."""
    annotations = {}
    blunders = []
    acc = {"white": [], "black": []}
    for i, mover in enumerate(turns):
        if i + 1 >= len(evals):
            break
        before = evals[i]
        after = evals[i + 1]
        if mover == chess.WHITE:
            loss = before - after
            acc["white"].append(move_accuracy(loss))
        else:
            loss = after - before
            acc["black"].append(move_accuracy(loss))

        if loss > 300:
            ann = "??"
        elif loss > 150:
            ann = "?"
        elif loss > 50:
            ann = "?!"
        elif loss < -200:
            ann = "!!"
        elif loss < -100:
            ann = "!"
        else:
            ann = ""
        annotations[i] = ann
        if ann in ("??", "?"):
            blunders.append(i)

    accuracy = {
        "white": round(sum(acc["white"]) / len(acc["white"])) if acc["white"] else None,
        "black": round(sum(acc["black"]) / len(acc["black"])) if acc["black"] else None,
    }
    return annotations, blunders, accuracy


def parse_position_input(text):
    """Load FEN or PGN. Returns (board_at_end, start_fen, move_sans)."""
    if text is None:
        raise ValueError("Пустой ввод")
    raw = text.strip()
    if not raw:
        raise ValueError("Пустой ввод")

    flat = " ".join(raw.split())
    if flat.split()[0].count("/") == 7:
        try:
            board = chess.Board(flat)
        except ValueError as exc:
            raise ValueError("Проверьте поля FEN") from exc
        if not board.is_valid():
            raise ValueError("Недопустимая шахматная позиция")
        return board, board.fen(), []

    try:
        game = chess.pgn.read_game(io.StringIO(raw))
    except Exception as exc:
        raise ValueError(f"Не удалось разобрать PGN/FEN: {exc}")
    if game is None or game.errors:
        raise ValueError("Не удалось разобрать PGN/FEN")
    mainline_moves = list(game.mainline_moves())
    looks_like_pgn = ("[" in raw or "FEN" in game.headers or "SetUp" in game.headers
                      or bool(mainline_moves)
                      or bool(re.search(r"(\*|1-0|0-1|1/2-1/2)", raw)))
    if not looks_like_pgn:
        raise ValueError("Не удалось разобрать PGN/FEN")

    start_board = game.board()
    if type(start_board) is not chess.Board or start_board.chess960 or not start_board.is_valid():
        raise ValueError("Нужна корректная позиция классических шахмат")
    start_fen = start_board.fen()
    board = start_board.copy()
    sans = []
    for move in mainline_moves:
        if board.is_game_over() or move not in board.legal_moves:
            raise ValueError(f"Недопустимый ход в PGN: {move.uci()}")
        sans.append(board.san(move))
        board.push(move)
    return board, start_fen, sans


def export_pgn_text(start_fen, moves, result="*", white="Игрок",
                    black="ChessBot", date=None, event="ChessBot"):
    game = chess.pgn.Game()
    game.headers["Event"] = event
    game.headers["Site"] = "Local"
    game.headers["Date"] = date or datetime.date.today().strftime("%Y.%m.%d")
    game.headers["Round"] = "1"
    game.headers["White"] = white
    game.headers["Black"] = black
    game.headers["Result"] = result
    game.setup(chess.Board(start_fen))
    node = game
    for move in moves:
        node = node.add_variation(move)
    return str(game)


def save_pgn_file(start_fen, moves, result, white="Игрок", black="ChessBot"):
    games_dir = os.path.join(BASE_DIR, "games")
    os.makedirs(games_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    base = os.path.join(games_dir, f"chessbot_{stamp}")
    path = base + ".pgn"
    suffix = 1
    while os.path.exists(path):
        path = f"{base}_{suffix}.pgn"
        suffix += 1
    text = export_pgn_text(start_fen, moves, result, white, black)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def copy_to_clipboard(text):
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        pass
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except Exception:
        return False


def get_clipboard_text():
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return text
    except Exception:
        pass
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        data = pygame.scrap.get(pygame.SCRAP_TEXT)
        if data:
            return data.decode("utf-8", errors="ignore").strip("\x00")
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Coordinates / chess helpers
# ---------------------------------------------------------------------------
def sq_xy(square, flipped=False):
    f = chess.square_file(square)
    r = chess.square_rank(square)
    col = 7 - f if flipped else f
    row = r if flipped else 7 - r
    rect = cell_rect(col, row)
    return rect.center


def cell_rect(col, row):
    x = col * BOARD_SIZE // 8
    y = row * BOARD_SIZE // 8
    return pygame.Rect(BOARD_X + x, y, (col + 1) * BOARD_SIZE // 8 - x,
                       (row + 1) * BOARD_SIZE // 8 - y)


def xy_sq(x, y, flipped=False):
    col = max(0, min(7, ((int(x) - BOARD_X + 1) * 8 - 1) // BOARD_SIZE))
    row = max(0, min(7, ((int(y) + 1) * 8 - 1) // BOARD_SIZE))
    f = 7 - col if flipped else col
    r = row if flipped else 7 - row
    return chess.square(f, r)


def square_from_visual(col, row, flipped=False):
    f = 7 - col if flipped else col
    r = row if flipped else 7 - row
    return chess.square(f, r)


def get_moves_for_square(board, square, force_side=False):
    piece = board.piece_at(square)
    if not piece:
        return []
    if not force_side:
        if piece.color != board.turn:
            return []
        return [m for m in board.legal_moves if m.from_square == square]
    try:
        temp_board = board.copy(stack=False)
        temp_board.turn = piece.color
        return [m for m in temp_board.legal_moves if m.from_square == square]
    except Exception:
        return []


def setup_animation(board, move, flipped):
    piece = board.piece_at(move.from_square)
    start = sq_xy(move.from_square, flipped)
    end = sq_xy(move.to_square, flipped)
    san = board.san(move)
    is_capture = board.is_capture(move)
    return (piece, move.from_square), start, end, san, is_capture


def get_promotion_buttons():
    btn_w, btn_h = 100, 100
    gap = 20
    total_w = 4 * btn_w + 3 * gap
    start_x = BOARD_X + (BOARD_SIZE - total_w) // 2
    start_y = (HEIGHT - btn_h) // 2
    buttons = []
    for i, pt in enumerate([chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]):
        rect = pygame.Rect(start_x + i * (btn_w + gap), start_y, btn_w, btn_h)
        buttons.append((rect, pt))
    return buttons


# ---------------------------------------------------------------------------
# Sound helpers
# ---------------------------------------------------------------------------
def init_audio():
    global audio_ready, SOUNDS
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
        info = pygame.mixer.get_init()
        if not info:
            return
        rate, fmt, channels = info
        channels = max(1, int(channels))

        def synthesize(segments):
            samples = array.array("h")
            for freq, dur, vol, decay, noise, bright in segments:
                n = max(1, int(rate * dur))
                for i in range(n):
                    t = i / rate
                    attack = min(1.0, i / max(1, int(rate * 0.003)))
                    release = min(1.0, (n - i) / max(1, int(rate * 0.012)))
                    env = attack * release * math.exp(-decay * t)
                    tone = (math.sin(2.0 * math.pi * freq * t)
                            + bright * math.sin(4.0 * math.pi * freq * t)
                            + bright * 0.35 * math.sin(6.0 * math.pi * freq * t))
                    if noise:
                        tone += noise * random.uniform(-1.0, 1.0) * math.exp(-decay * 4.0 * t)
                    value = int(32767 * vol * env * tone / (1.3 + bright))
                    value = max(-32768, min(32767, value))
                    for _ in range(channels):
                        samples.append(value)
            return pygame.mixer.Sound(buffer=samples.tobytes())

        SOUNDS = {
            "move": synthesize([(210, 0.055, 0.45, 55.0, 0.35, 0.35)]),
            "capture": synthesize([(120, 0.12, 0.65, 30.0, 0.55, 0.25)]),
            "check": synthesize([
                (880, 0.09, 0.40, 26.0, 0.0, 0.25),
                (1320, 0.13, 0.38, 22.0, 0.0, 0.20),
            ]),
            "end": synthesize([
                (523.25, 0.12, 0.35, 16.0, 0.0, 0.20),
                (659.25, 0.12, 0.35, 16.0, 0.0, 0.20),
                (783.99, 0.24, 0.38, 12.0, 0.0, 0.20),
            ]),
        }
        audio_ready = True
    except Exception:
        audio_ready = False
        SOUNDS = {}


def play_sound(name, settings):
    if not audio_ready or not settings.get("sound_enabled", True):
        return
    sound = SOUNDS.get(name)
    if sound is not None:
        try:
            sound.play()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Engine helpers (all calls hold engine_lock)
# ---------------------------------------------------------------------------
def configure_engine_locked(engine, skill=20, draw_score=0):
    options = {}
    if "Skill Level" in engine.options:
        options["Skill Level"] = max(0, min(20, int(skill)))
    if "Draw Score" in engine.options:
        options["Draw Score"] = max(0, min(100, int(draw_score)))
    if options:
        engine.configure(options)


def extract_score(info, fallback=None):
    try:
        value = info["score"].white().score(mate_score=10000)
        return fallback if value is None else value
    except Exception:
        return fallback


def background_analyse_game(start_fen, moves, engine, token, analysis_time):
    board = chess.Board(start_fen)
    turns, evals, best_moves = [], [], []

    def cancelled():
        return analysis_state["token"] != token or analysis_state["cancel"]

    try:
        for index in range(len(moves) + 1):
            if cancelled():
                return
            if index:
                turns.append(board.turn)
                board.push(moves[index - 1])
            if board.is_game_over():
                score = {None: 0, True: 10000, False: -10000}[board.outcome().winner]
                best = None
            else:
                with engine_lock:
                    if cancelled():
                        return
                    configure_engine_locked(engine)
                    info = engine.analyse(board, chess.engine.Limit(time=analysis_time))
                    score = extract_score(info)
                    best = (info.get("pv") or [None])[0]
                if score is None:
                    raise ValueError("Нет оценки позиции")
            if cancelled():
                return
            evals.append(score)
            best_moves.append(best)
            analysis_state["progress"] = int(100 * (index + 1) / (len(moves) + 1))
        annotations, blunders, accuracy = compute_analysis(evals, turns)
        if not cancelled():
            analysis_state.update(evals=evals, annotations=annotations, blunders=blunders,
                                  accuracy=accuracy, best_moves=best_moves, running=False,
                                  done=True, progress=100)
    except Exception as exc:
        if not cancelled():
            analysis_state.update(running=False, done=False, error=True)
            print(f"Analysis error: {exc}")


def background_review_analyse(board_copy, engine, index, gen, analysis_time):
    try:
        with engine_lock:
            if review_result.get("gen") != gen:
                return
            configure_engine_locked(engine, 20, 0)
            info = engine.analyse(board_copy, chess.engine.Limit(time=max(0.1, float(analysis_time))))
            score = extract_score(info)
            pv = info.get("pv") or []
            best_move = pv[0] if pv else None
            if review_result.get("gen") == gen:
                review_result.update({"done": True, "score": score,
                                      "best_move": best_move, "index": index})
    except Exception:
        if review_result.get("gen") == gen:
            review_result.update({"done": True, "score": None,
                                  "best_move": None, "index": index})


def background_eval(board_copy, engine, gen, analysis_time=0.15):
    try:
        with engine_lock:
            if eval_result.get("gen") != gen:
                return
            configure_engine_locked(engine, 20, 0)
            info = engine.analyse(board_copy, chess.engine.Limit(time=max(0.05, float(analysis_time))))
            score = extract_score(info)
            if eval_result.get("gen") == gen:
                eval_result.update({"done": True, "score": score})
    except Exception:
        if eval_result.get("gen") == gen:
            eval_result.update({"done": True, "score": None})


def background_hint(board_copy, engine, gen):
    try:
        with engine_lock:
            if hint_result.get("gen") != gen:
                return
            configure_engine_locked(engine, 20, 0)
            info = engine.analyse(board_copy, chess.engine.Limit(time=0.7))
            pv = info.get("pv") or []
            move = pv[0] if pv else None
            score = extract_score(info)
            if hint_result.get("gen") == gen:
                hint_result.update({"done": True, "move": move, "score": score})
    except Exception:
        if hint_result.get("gen") == gen:
            hint_result.update({"done": True, "move": None, "score": None})


def background_think(board_copy, engine, opponent, gen, settings, remaining=None, auto=False):
    target = white_bot_result if auto else bot_result
    move = score = None
    try:
        with engine_lock:
            if target["gen"] != gen:
                return
            if not auto and random.random() < opponent["blunder"]:
                move = random.choice(list(board_copy.legal_moves))
            else:
                result = engine_move(
                    engine, board_copy, 20 if auto else opponent["skill"],
                    22 if auto else opponent["depth"],
                    settings["white_bot_time"] if auto else opponent["time"],
                    settings["white_bot_draw_score" if auto else "bot_draw_score"],
                    remaining,
                )
                move = result.move
                score = extract_score(result.info)
    except Exception as exc:
        print(f"Engine error: {exc}")
    if target["gen"] == gen:
        target.update(move=move, score=score, done=True)


# ---------------------------------------------------------------------------
# Drawing: board and shared elements
# ---------------------------------------------------------------------------
def draw_text_with_outline(surface, text, font, x, y, color, outline_color=(0, 0, 0)):
    outline_surf = font.render(text, True, outline_color)
    for dx in (-2, 0, 2):
        for dy in (-2, 0, 2):
            if dx != 0 or dy != 0:
                surface.blit(outline_surf, (x + dx, y + dy))
    text_surf = font.render(text, True, color)
    surface.blit(text_surf, (x, y))


_ARROW_LAYER = None
_ARROW_LAYER_KEY = None


def draw_arrow(surface, start_pos, end_pos, color=(255, 255, 0, 180)):
    global _ARROW_LAYER, _ARROW_LAYER_KEY
    dx = end_pos[0] - start_pos[0]
    dy = end_pos[1] - start_pos[1]
    length = math.hypot(dx, dy)
    if length < 10:
        return
    angle = math.atan2(dy, dx)
    arrow_size = 25
    line_end_x = end_pos[0] - math.cos(angle) * (arrow_size - 5)
    line_end_y = end_pos[1] - math.sin(angle) * (arrow_size - 5)

    key = (WIDTH, HEIGHT, UI_SCALE)
    if _ARROW_LAYER is None or _ARROW_LAYER_KEY != key:
        _ARROW_LAYER = make_layer(WIDTH, HEIGHT)
        _ARROW_LAYER_KEY = key
    arrow_surf = _ARROW_LAYER
    arrow_surf.fill((0, 0, 0, 0))
    pygame.draw.line(arrow_surf, color, start_pos, (line_end_x, line_end_y), 11)
    left_x = end_pos[0] - math.cos(angle - math.pi / 6) * arrow_size
    left_y = end_pos[1] - math.sin(angle - math.pi / 6) * arrow_size
    right_x = end_pos[0] - math.cos(angle + math.pi / 6) * arrow_size
    right_y = end_pos[1] - math.sin(angle + math.pi / 6) * arrow_size
    pygame.draw.polygon(arrow_surf, color, [end_pos, (left_x, left_y), (right_x, right_y)])
    surface.blit(arrow_surf, (0, 0))


def draw_brilliant_badge(screen, square, flipped=False):
    """Draw a teal '!!' badge at the top-right corner of the piece square."""
    cx, cy = sq_xy(square, flipped)
    radius = max(11, int(SQ_SIZE * 0.17))
    bx = cx + int(SQ_SIZE * 0.28)
    by = cy - int(SQ_SIZE * 0.28)
    pygame.draw.circle(screen, (8, 110, 115), (bx, by), radius + 2)
    pygame.draw.circle(screen, (22, 175, 175), (bx, by), radius)
    font = get_font(max(9, int(radius * 0.95)), True)
    surf = font.render("!!", True, (250, 255, 255))
    screen.blit(surf, (bx - surf.get_width() // 2, by - surf.get_height() // 2))


def draw_board(screen, board, flipped=False, selected_square=None, valid_moves=None,
               inspect_moves=None, anim_piece=None, anim_pos=None,
               drag_piece=None, drag_pos=None, drag_from_sq=None,
               last_move=None, white_time=None, black_time=None,
               brilliant_square=None):
    font_coord = get_font(max(10, int(SQ_SIZE * 15 / 112)), True)
    if valid_moves is None:
        valid_moves = []
    if inspect_moves is None:
        inspect_moves = []

    # Keep one opaque snapshot per viewport. Moving pieces, badges and
    # clocks stay live, so animation frames reuse the same position.
    hidden = (anim_piece[1] if anim_piece else None,
              drag_from_sq if drag_piece is not None else None)
    if isinstance(screen, Viewport):
        key = (BOARD_X, BOARD_SIZE, UI_SCALE, WHITE_SQ, BLACK_SQ, flipped,
               board.pawns, board.knights, board.bishops, board.rooks, board.queens,
               board.kings, board.occupied_co[chess.WHITE], board.turn, last_move,
               selected_square, tuple(valid_moves), tuple(inspect_moves), hidden)
        old, image = screen.board_cache
        if key == old:
            screen.blit(image, (BOARD_X, 0))
        else:
            _draw_position(screen, board, flipped, selected_square, valid_moves,
                           inspect_moves, hidden, last_move, font_coord)
            x = round(BOARD_X * UI_SCALE)
            region = pygame.Rect(x, 0, round((BOARD_X + BOARD_SIZE) * UI_SCALE) - x,
                                 round(BOARD_SIZE * UI_SCALE)).clip(screen.raw.get_rect())
            screen.board_cache = key, screen.raw.subsurface(region).copy()
    else:
        _draw_position(screen, board, flipped, selected_square, valid_moves,
                       inspect_moves, hidden, last_move, font_coord)

    if anim_piece and anim_pos:
        draw_piece(screen, anim_piece[0], anim_pos)
    if drag_piece is not None and drag_pos is not None:
        draw_piece(screen, drag_piece, drag_pos)
    if brilliant_square is not None:
        draw_brilliant_badge(screen, brilliant_square, flipped)
    if white_time is not None and black_time is not None:
        _draw_compact_clocks(screen, flipped, white_time, black_time)


def _draw_position(screen, board, flipped, selected_square, valid_moves,
                   inspect_moves, hidden, last_move, font_coord):
    try:
        is_check = board.is_check()
        king_sq = board.king(board.turn) if is_check else None
    except Exception:
        is_check = False
        king_sq = None

    for row in range(8):
        for col in range(8):
            square = square_from_visual(col, row, flipped)
            is_white_sq = (row + col) % 2 == 0
            color = WHITE_SQ if is_white_sq else BLACK_SQ

            if last_move and square in (last_move.from_square, last_move.to_square):
                color = (205, 210, 100) if is_white_sq else (150, 160, 50)
            if is_check and square == king_sq:
                color = CHECK_SQ

            rect = cell_rect(col, row)
            pygame.draw.rect(screen, color, rect)

            if selected_square is not None and square == selected_square:
                pygame.draw.rect(screen, HIGHLIGHT, rect, 5)

            coord_color = BLACK_SQ if is_white_sq else WHITE_SQ
            if row == 7:
                letter = "abcdefgh"[chess.square_file(square)]
                text_surf = font_coord.render(letter, True, coord_color)
                screen.blit(text_surf, (rect.x + SQ_SIZE - text_surf.get_width() - 5,
                                        rect.y + SQ_SIZE - text_surf.get_height() - 3))
            if col == 0:
                number = str(chess.square_rank(square) + 1)
                text_surf = font_coord.render(number, True, coord_color)
                screen.blit(text_surf, (rect.x + 5, rect.y + 4))

    if valid_moves or inspect_moves:
        marker = make_layer(SQ_SIZE, SQ_SIZE)
        for move in valid_moves:
            cx, cy = sq_xy(move.to_square, flipped)
            marker.fill((0, 0, 0, 0))
            if board.piece_at(move.to_square):
                pygame.draw.circle(marker, (255, 0, 0, 170), (SQ_SIZE // 2, SQ_SIZE // 2),
                                   SQ_SIZE // 2 - 5, 6)
            else:
                pygame.draw.circle(marker, (50, 50, 50, 105), (SQ_SIZE // 2, SQ_SIZE // 2),
                                   SQ_SIZE // 6)
            screen.blit(marker, (cx - SQ_SIZE // 2, cy - SQ_SIZE // 2))

        for move in inspect_moves:
            cx, cy = sq_xy(move.to_square, flipped)
            marker.fill((0, 0, 0, 0))
            if board.piece_at(move.to_square):
                pygame.draw.circle(marker, (0, 150, 255, 180), (SQ_SIZE // 2, SQ_SIZE // 2),
                                   SQ_SIZE // 2 - 5, 6)
            else:
                pygame.draw.circle(marker, (0, 150, 255, 150), (SQ_SIZE // 2, SQ_SIZE // 2),
                                   SQ_SIZE // 6)
            screen.blit(marker, (cx - SQ_SIZE // 2, cy - SQ_SIZE // 2))

    for square, piece in board.piece_map().items():
        if not piece:
            continue
        if square in hidden:
            continue
        draw_piece(screen, piece, sq_xy(square, flipped))


def _draw_compact_clocks(screen, flipped, white_time, black_time):
    # Compact mode keeps the clocks in the margin outside the board.
    margin = max(BOARD_X, WIDTH - BOARD_X - BOARD_SIZE)
    x = BOARD_X + BOARD_SIZE + (margin - 112) // 2
    if margin >= 112:
        for i, side in enumerate((flipped, not flipped)):
            rect = pygame.Rect(x, 62 if i == 0 else BOARD_SIZE - 58, 112, 48)
            seconds = white_time if side else black_time
            pygame.draw.rect(screen, lobby.CARD, rect, border_radius=10)
            draw_fitted_text(screen, format_time(seconds), rect,
                             TIMER_RED if seconds < 20 else lobby.WHITE, 24)


def draw_piece(screen, piece, center, size=None):
    size = size or SQ_SIZE
    shape = artwork.chess_piece(piece.symbol().lower(), piece.color)
    artwork.blit_svg(screen, shape, (center[0] - size // 2, center[1] - size // 2, size, size))


def draw_promotion_menu(screen, player):
    overlay = make_layer(BOARD_SIZE, HEIGHT)
    overlay.fill((0, 0, 0, 150))
    screen.blit(overlay, (BOARD_X, 0))
    title = get_font(30, True).render("Выберите фигуру (Esc — отмена)", True, (255, 255, 255))
    screen.blit(title, (BOARD_X + BOARD_SIZE // 2 - title.get_width() // 2, HEIGHT // 2 - 155))

    buttons = get_promotion_buttons()
    mouse_pos = pygame.mouse.get_pos()
    for rect, pt in buttons:
        lobby.tile(screen, rect, mouse_pos, rect.collidepoint(mouse_pos))
        if not player:
            pygame.draw.rect(screen, (177, 201, 202), rect.inflate(-5, -5), border_radius=8)
        draw_piece(screen, chess.Piece(pt, player), rect.center, 90)


def draw_eval_bar(surface, rect, score, with_text=True):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, (45, 45, 50), rect, border_radius=5)
    prob = win_prob(score)
    fill_w = int(rect.width * prob)
    if fill_w > 0:
        pygame.draw.rect(surface, (235, 235, 235),
                         pygame.Rect(rect.x, rect.y, fill_w, rect.height), border_radius=5)
    pygame.draw.rect(surface, (100, 100, 110), rect, 1, border_radius=5)
    if with_text and score is not None:
        label = format_eval(score)
        font = get_font(13, True)
        text = font.render(label, True, (20, 20, 20) if prob > 0.5 else (245, 245, 245))
        tx = rect.x + fill_w - text.get_width() - 5 if prob > 0.5 else rect.x + fill_w + 5
        tx = max(rect.x + 4, min(rect.right - text.get_width() - 4, tx))
        surface.blit(text, (tx, rect.y + (rect.height - text.get_height()) // 2))


def draw_eval_graph(surface, rect, evals, current_index):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, (32, 32, 38), rect, border_radius=6)
    pygame.draw.rect(surface, (75, 75, 85), rect, 1, border_radius=6)
    mid_y = rect.centery
    pygame.draw.line(surface, (75, 75, 85), (rect.x + 4, mid_y), (rect.right - 4, mid_y), 1)

    if not evals:
        text = get_font(14).render("График оценки появится после разбора", True, (130, 130, 140))
        surface.blit(text, (rect.centerx - text.get_width() // 2,
                            rect.centery - text.get_height() // 2))
        return

    def point(i, score):
        x = rect.x + 6
        if len(evals) > 1:
            x = rect.x + 6 + (rect.width - 12) * i / (len(evals) - 1)
        if score is None:
            score = 0
        score = max(-1000, min(1000, score))
        y = rect.centery - (score / 1000.0) * (rect.height / 2 - 6)
        return int(x), int(y)

    if len(evals) > 1:
        points = [point(i, score) for i, score in enumerate(evals)]
        pygame.draw.lines(surface, (100, 190, 255), False, points, 2)
    idx = max(0, min(len(evals) - 1, current_index))
    mx, my = point(idx, evals[idx])
    pygame.draw.circle(surface, (255, 230, 100), (mx, my), 4)
    label = format_eval(evals[idx])
    text = get_font(13, True).render(label, True, sel_color(evals[idx]))
    surface.blit(text, (rect.x + 6, rect.y + 4))


def wrap_text(text, font, max_width, max_lines):
    lines = []
    for paragraph in (text or "")[-max_lines * max_width:].splitlines() or [""]:
        words = paragraph.split(" ")
        line = ""
        for word in words:
            test = (line + " " + word).strip()
            if font.size(test)[0] <= max_width:
                line = test
            else:
                if line:
                    lines.append(line)
                line = ""
                while font.size(word)[0] > max_width:
                    lo, hi = 1, len(word)
                    while lo < hi:
                        mid = (lo + hi + 1) // 2
                        if font.size(word[:mid])[0] <= max_width:
                            lo = mid
                        else:
                            hi = mid - 1
                    cut = lo
                    lines.append(word[:cut])
                    word = word[cut:]
                line = word
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    return lines


def draw_toast(screen, text, color, center_x=GAME_SIZE // 2, y=12, max_width=760):
    if not text:
        return
    font = fit_text(text, max_width, 22, 14, bold=True)
    surf = font.render(text, True, color)
    rect = pygame.Rect(center_x - surf.get_width() // 2 - 14, y, surf.get_width() + 28,
                       surf.get_height() + 10)
    bg = make_layer(rect.width, rect.height)
    pygame.draw.rect(bg, (15, 15, 15, 190), pygame.Rect(0, 0, rect.width, rect.height),
                     border_radius=8)
    screen.blit(bg, rect)
    screen.blit(surf, (rect.x + 14, rect.y + 5))


def draw_load_modal(screen, text, error, mouse_pos):
    overlay = make_layer(WIDTH, HEIGHT)
    overlay.fill((0, 0, 0, 180))
    screen.blit(overlay, (0, 0))
    panel = pygame.Rect((WIDTH - 690) // 2, 230, 690, 385)
    pygame.draw.rect(screen, lobby.PANEL, panel, border_radius=16)
    pygame.draw.rect(screen, (95, 95, 110), panel, 2, border_radius=16)
    title = get_font(30, True).render("Загрузить PGN или FEN", True, (255, 255, 255))
    screen.blit(title, (panel.centerx - title.get_width() // 2, panel.y + 20))
    hint = get_font(15).render("Вставьте PGN (Ctrl+V) или FEN. Enter — загрузить, Esc — отмена.",
                               True, (180, 180, 190))
    screen.blit(hint, (panel.centerx - hint.get_width() // 2, panel.y + 62))

    box = pygame.Rect(panel.x + 30, panel.y + 96, panel.width - 60, 150)
    pygame.draw.rect(screen, lobby.BG, box, border_radius=8)
    pygame.draw.rect(screen, lobby.MINT, box, 2, border_radius=8)
    font_text = get_font(16, name="consolas,dejavusansmono,monospace")
    lines = wrap_text(text + "|", font_text, box.width - 20, 6)
    for i, line in enumerate(lines):
        screen.blit(font_text.render(line, True, (230, 230, 230)),
                    (box.x + 10, box.y + 8 + i * 22))

    if error:
        error = error[:75]
        err_font = fit_text(error, panel.width - 60, 17, 12, bold=True)
        err = err_font.render(error, True, (255, 110, 110))
        screen.blit(err, (panel.centerx - err.get_width() // 2, box.bottom + 14))
    else:
        note = get_font(15).render("PGN загрузится в конечную позицию, FEN — как стартовая.",
                                   True, (140, 140, 150))
        screen.blit(note, (panel.centerx - note.get_width() // 2, box.bottom + 14))

    draw_button(screen, pygame.Rect(panel.centerx - 150, panel.bottom - 58, 140, 42),
                "Загрузить", GREEN_BTN, GREEN_BTN_HOVER, mouse_pos, max_size=17, min_size=12)
    draw_button(screen, pygame.Rect(panel.centerx + 10, panel.bottom - 58, 140, 42),
                "Отмена", RED_BTN, RED_BTN_HOVER, mouse_pos, max_size=17, min_size=12)


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------
def draw_menu(screen, opponents, settings, selected_time_idx, mouse_pos,
              selected=0, player=True, page=0):
    return lobby.draw_setup(screen, opponents, settings, selected_time_idx, mouse_pos,
                            TIME_OPTIONS, selected, player, page)


# ---------------------------------------------------------------------------
# Sidebars / post-game
# ---------------------------------------------------------------------------
PLAY_BUTTONS_Y = 552
REVIEW_MOVES_Y = 86
REVIEW_ROW_H = 28
REVIEW_VISIBLE = 13


def sidebar_content_width():
    return max(260, SIDEBAR_W - 2 * SIDEBAR_OX)


def panel_toggle_rect():
    return pygame.Rect(WIDTH - 44, 8, 36, 36)


def draw_panel_toggle(screen, collapsed, mouse_pos):
    rect = panel_toggle_rect()
    hover = rect.collidepoint(mouse_pos)
    base = lobby.CARD
    hover_col = lobby.HOVER
    pygame.draw.rect(screen, hover_col if hover else base, rect, border_radius=8)
    pygame.draw.rect(screen, (190, 190, 200), rect, 1, border_radius=8)
    # A panel icon avoids confusing collapse with closing the application.
    pygame.draw.rect(screen, lobby.WHITE, rect.inflate(-14, -18), 2, border_radius=3)
    x = rect.centerx + 3
    pygame.draw.line(screen, lobby.MINT if collapsed else lobby.WHITE,
                     (x, rect.centery - 8), (x, rect.centery + 8), 2)


def draw_divider(screen, mouse_pos):
    near = abs(mouse_pos[0] - SIDEBAR_X) <= 7
    color = (160, 170, 205) if near else (90, 90, 100)
    pygame.draw.line(screen, color, (SIDEBAR_X, 0), (SIDEBAR_X, HEIGHT), 4 if near else 2)
    if near:
        pygame.draw.circle(screen, color, (SIDEBAR_X, HEIGHT // 2), 5)


def get_play_buttons():
    x0 = SIDEBAR_X + SIDEBAR_OX
    cw = sidebar_content_width()
    gap = 12
    colw = (cw - gap) // 2
    y = PLAY_BUTTONS_Y
    return {
        "undo": pygame.Rect(x0, y, colw, 46),
        "hint": pygame.Rect(x0 + colw + gap, y, colw, 46),
        "pause": pygame.Rect(x0, y + 56, colw, 46),
        "flip": pygame.Rect(x0 + colw + gap, y + 56, colw, 46),
        "fen": pygame.Rect(x0, y + 112, colw, 46),
        "pgn": pygame.Rect(x0 + colw + gap, y + 112, colw, 46),
        "resign": pygame.Rect(x0, y + 168, colw, 48),
        "menu": pygame.Rect(x0 + colw + gap, y + 168, colw, 48),
    }


def get_review_buttons():
    x0 = SIDEBAR_X + SIDEBAR_OX
    cw = sidebar_content_width()
    gap = 12
    colw = (cw - gap) // 2
    y = 694
    return {
        "next_mistake": pygame.Rect(x0, y, colw, 46),
        "toggle_analysis": pygame.Rect(x0 + colw + gap, y, colw, 46),
        "menu": pygame.Rect(x0, y + 56, colw, 46),
        "back": pygame.Rect(x0 + colw + gap, y + 56, colw, 46),
    }


def draw_play_sidebar(screen, opponent, move_sans, eval_score, game_state, paused,
                      autoplay, mouse_pos, message, message_color, player=True,
                      times=None, turn=True, start_ply=0):
    if isinstance(screen, Viewport):
        clocks = tuple((format_time(t), t < 20) for t in times) if times else None
        dots = pygame.time.get_ticks() // 350 if game_state.endswith("THINKING") else None
        hover = next((name for name, rect in get_play_buttons().items()
                      if rect.collidepoint(mouse_pos)), None)
        panel_key = (SIDEBAR_X, SIDEBAR_W, UI_SCALE, dict(opponent or {}), len(move_sans),
               tuple(move_sans[-18:]), eval_score, game_state, paused, autoplay,
               hover, abs(mouse_pos[0] - SIDEBAR_X) <= 7, message, message_color,
               player, clocks, turn, start_ply, dots)
        old, image = screen.sidebar_cache
        if panel_key == old:
            screen.blit(image, (SIDEBAR_X, 0))
            draw_divider(screen, mouse_pos)
            return
    bg_x = SIDEBAR_X
    cw = sidebar_content_width()
    inner_w = cw - 25
    pygame.draw.rect(screen, SIDEBAR_COLOR, (bg_x, 0, SIDEBAR_W, HEIGHT))
    draw_divider(screen, mouse_pos)
    x0 = SIDEBAR_X + SIDEBAR_OX

    name = lobby.opponent_name(opponent) if opponent else "Бот"
    key = artwork.identity(opponent) if opponent else "custom"
    artwork.draw_portrait(screen, key, (x0, 10, 48, 48))
    draw_fitted_text(screen, name, (x0 + 51, 5, cw - 79, 32), lobby.WHITE, 22, align="left")
    if opponent:
        draw_fitted_text(screen, lobby.rating(opponent), (x0 + 51, 33, cw - 65, 24),
                         lobby.SUB, 15, align="left")
    for idx, side in enumerate((True, False)):
        rect = pygame.Rect(x0 + idx * ((cw + 12) // 2), 73, (cw - 12) // 2, 70)
        active = turn == side and not paused
        pygame.draw.rect(screen, lobby.FOCUS if active else lobby.CARD, rect, border_radius=12)
        if active:
            pygame.draw.rect(screen, lobby.MINT, rect, 2, border_radius=12)
        label = ("Белые" if side else "Чёрные") + (" · Вы" if side == player else " · Бот")
        draw_fitted_text(screen, label, (rect.x, 78, rect.w, 24), lobby.SUB, 15)
        value = format_time(times[idx]) if times else "Без таймера"
        color = TIMER_RED if times and times[idx] < 20 else lobby.WHITE
        draw_fitted_text(screen, value, (rect.x, 101, rect.w, 36), color, 26 if times else 17)
    draw_eval_bar(screen, pygame.Rect(x0, 159, cw, 9), eval_score, with_text=False)
    draw_fitted_text(screen, format_eval(eval_score), (x0 + cw - 102, 177, 110, 30),
                     lobby.WHITE, 17, align="right")

    if paused:
        status, status_col = "|| ПАУЗА", ORANGE_BTN_HOVER
    elif game_state == "WHITE_BOT_THINKING":
        dots = "." * (1 + (pygame.time.get_ticks() // 350) % 3)
        status, status_col = f"● Авто-бот думает{dots}", AUTO_COLOR
    elif game_state == "BOT_THINKING":
        dots = "." * (1 + (pygame.time.get_ticks() // 350) % 3)
        status, status_col = f"● Бот думает{dots}", AUTO_COLOR
    elif game_state in ("ANIMATING_PLAYER", "ANIMATING_BOT"):
        status, status_col = "● Ход...", (200, 200, 200)
    else:
        status, status_col = "● Ваш ход", lobby.MINT
    if autoplay:
        status += "  ·  АВТО-ИГРА"
        status_col = AUTO_COLOR
    draw_fitted_text(screen, status, (x0 - 8, 177, cw - 75, 30), status_col, 17, align="left")
    pygame.draw.rect(screen, lobby.BG, (x0, 225, cw, 308), border_radius=12)
    for col, header in enumerate(("Белые", "Чёрные")):
        w = (cw - 64) // 2
        draw_fitted_text(screen, header, (x0 + 60 + col * w, 232, w, 28),
                         lobby.SUB, 15, align="left")
    pygame.draw.line(screen, lobby.EDGE, (x0 + 14, 267), (x0 + cw - 14, 267))
    if not move_sans:
        draw_piece(screen, chess.Piece(chess.KNIGHT, True), (x0 + cw // 2, 365), 62)
        draw_fitted_text(screen, "Здесь появятся ходы партии", (x0, 407, cw, 42), lobby.SUB, 16, bold=True)
    rows = move_rows(len(move_sans), start_ply, len(move_sans), 8)
    for row, (number, white, black) in enumerate(rows):
        y = 274 + row * 31
        if len(move_sans) - 1 in (white, black):
            pygame.draw.rect(screen, lobby.CARD, (x0 + 6, y, cw - 12, 28), border_radius=6)
        draw_fitted_text(screen, f"{number}.", (x0 + 6, y, 56, 27), lobby.SUB, 15)
        for col, idx in enumerate((white, black)):
            if 0 <= idx < len(move_sans):
                width = (cw - 64) // 2
                color = lobby.MINT if idx == len(move_sans) - 1 else lobby.WHITE
                draw_fitted_text(screen, move_sans[idx], (x0 + 60 + col * width, y, width, 27),
                                 color, 17, align="left")
    buttons = get_play_buttons()
    pause_label = "Продолжить (P)" if paused else "Пауза (P)"
    draw_button(screen, buttons["undo"], "Отмена (U)", lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=17, min_size=11)
    draw_button(screen, buttons["hint"], "Подсказка (H)", (33, 113, 101), TEAL_BTN_HOVER,
                mouse_pos, max_size=17, min_size=11)
    draw_button(screen, buttons["pause"], pause_label, lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=17, min_size=11, selected=paused)
    draw_button(screen, buttons["flip"], "Перевернуть (F)", lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=17, min_size=11)
    draw_button(screen, buttons["fen"], "Копировать FEN", lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=16, min_size=10)
    draw_button(screen, buttons["pgn"], "Сохранить PGN", lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=16, min_size=10)
    draw_button(screen, buttons["menu"], "В меню (Esc)", lobby.CARD, lobby.HOVER, mouse_pos, max_size=17)
    draw_button(screen, buttons["resign"], "Сдаться", RED_BTN, RED_BTN_HOVER,
                mouse_pos, max_size=18, min_size=12)

    pygame.draw.line(screen, lobby.EDGE, (x0, 790), (x0 + cw, 790))
    font_msg = get_font(15, True)
    lines = wrap_text(message, font_msg, cw, 4)
    for idx, line in enumerate(lines):
        surf = font_msg.render(line, True, message_color)
        screen.blit(surf, (x0, 802 + idx * 21))
    if isinstance(screen, Viewport):
        region = screen.raw.get_rect()
        region.x = round(SIDEBAR_X * UI_SCALE)
        region.width = screen.raw.get_width() - region.x
        screen.sidebar_cache = panel_key, screen.raw.subsurface(region).copy()


def draw_review_sidebar(screen, review_board, move_sans, review_index, analysis_state,
                        review_result, show_annotations, mouse_pos, message, message_color):
    bg_x = SIDEBAR_X
    cw = sidebar_content_width()
    inner_w = cw - 25
    pygame.draw.rect(screen, SIDEBAR_COLOR, (bg_x, 0, SIDEBAR_W, HEIGHT))
    draw_divider(screen, mouse_pos)
    x0 = SIDEBAR_X + SIDEBAR_OX

    title = get_font(25, True).render("Разбор партии", True, lobby.WHITE)
    screen.blit(title, (x0, 14))
    instr_text = "← / → ходы · клик по списку · R назад"
    instr = fit_text(instr_text, inner_w, 14, 10).render(instr_text, True, (180, 180, 190))
    screen.blit(instr, (x0, 52))
    pygame.draw.rect(screen, lobby.BG, (x0 - 8, 77, cw + 16, 375), border_radius=12)

    total = len(move_sans)
    rows = move_rows(total, review_board.ply() - review_index, review_index, REVIEW_VISIBLE)
    annotations = analysis_state.get("annotations", {}) if show_annotations else {}
    colw = (cw - 56) // 2
    for row, (number, i_white, i_black) in enumerate(rows):
        y = REVIEW_MOVES_Y + row * REVIEW_ROW_H
        row_rect = pygame.Rect(x0 - 9, y - 2, cw + 18, REVIEW_ROW_H - 2)
        is_current_pair = any(idx == review_index - 1 for idx in (i_white, i_black))
        if is_current_pair:
            pygame.draw.rect(screen, lobby.FOCUS, row_rect, border_radius=4)
        elif row_rect.collidepoint(mouse_pos):
            pygame.draw.rect(screen, lobby.CARD, row_rect, border_radius=4)

        screen.blit(get_font(14, True).render(f"{number}.", True, (145, 145, 155)),
                    (x0 + 22, y + 2))
        if 0 <= i_white < total:
            san = move_sans[i_white]
            color = lobby.MINT if i_white == review_index - 1 else (220, 220, 220)
            screen.blit(fit_text(san, max(56, colw - 28), 16, 11, bold=True).render(
                san, True, color), (x0 + 56, y))
            ann = annotations.get(i_white, "")
            if ann:
                screen.blit(get_font(16, True).render(
                    ann, True, ANN_COLORS.get(ann, (220, 220, 220))),
                    (x0 + 56 + max(56, colw - 28) + 8, y))
        if i_black < total:
            san = move_sans[i_black]
            color = lobby.MINT if i_black == review_index - 1 else (220, 220, 220)
            black_x = x0 + 56 + colw
            screen.blit(fit_text(san, max(56, colw - 36), 16, 11, bold=True).render(
                san, True, color), (black_x, y))
            ann = annotations.get(i_black, "")
            if ann:
                screen.blit(get_font(16, True).render(
                    ann, True, ANN_COLORS.get(ann, (220, 220, 220))),
                    (black_x + max(56, colw - 36) + 8, y))

    evals = analysis_state.get("evals", [])
    graph_rect = pygame.Rect(x0 + 25, 458, inner_w, 86)
    draw_eval_graph(screen, graph_rect, evals, review_index)

    rv_matches = review_result.get("done") and review_result.get("index") == review_index
    current_score = review_result.get("score") if rv_matches else None
    if current_score is None and evals and 0 <= review_index < len(evals):
        current_score = evals[review_index]
    score_text = f"Оценка: {format_eval(current_score)}"
    screen.blit(get_font(25, True).render(score_text, True, sel_color(current_score)),
                (x0 + 25, 556))

    best_move = review_result.get("best_move") if rv_matches else None
    best_san = None
    if best_move is not None:
        try:
            best_san = review_board.san(best_move)
        except Exception:
            best_san = best_move.uci()
    best_text = f"Лучший ход: {best_san}" if best_san else ("Партия завершена" if review_board.is_game_over() else "Лучший ход: …")
    screen.blit(fit_text(best_text, inner_w, 18, 11, bold=True).render(best_text, True, (120, 205, 255)),
                (x0 + 25, 594))

    accuracy = analysis_state.get("accuracy", {}) or {}
    w_acc = accuracy.get("white")
    b_acc = accuracy.get("black")
    acc_text = "Точность: —"
    if w_acc is not None or b_acc is not None:
        acc_text = (f"Точность: белые {w_acc if w_acc is not None else '—'}% · "
                    f"чёрные {b_acc if b_acc is not None else '—'}%")
    screen.blit(fit_text(acc_text, inner_w, 16, 11, bold=True).render(acc_text, True, (205, 205, 215)),
                (x0 + 25, 624))

    if analysis_state.get("running"):
        status, status_col = f"Анализ партии: {analysis_state.get('progress', 0)}%", AUTO_COLOR
    elif analysis_state.get("error"):
        status, status_col = "Ошибка движка. Повторите анализ", ANN_BLUNDER
    elif analysis_state.get("done"):
        status, status_col = "Анализ партии готов", (130, 235, 140)
    else:
        status, status_col = "Анализ не запущен", (150, 150, 160)
    screen.blit(fit_text(status, inner_w, 15, 11, bold=True).render(status, True, status_col),
                (x0 + 25, 654))

    buttons = get_review_buttons()
    toggle_label = "Стоп анализ" if analysis_state.get("running") else (
        "Переразбор" if analysis_state.get("done") else "Запустить разбор")
    draw_button(screen, buttons["next_mistake"], "След. ошибка", (32, 115, 99),
                TEAL_BTN_HOVER, mouse_pos, max_size=17, min_size=11)
    draw_button(screen, buttons["toggle_analysis"], toggle_label, lobby.CARD,
                lobby.HOVER, mouse_pos, max_size=17, min_size=10)
    draw_button(screen, buttons["menu"], "В меню", lobby.CARD, lobby.HOVER,
                mouse_pos, max_size=17, min_size=11)
    draw_button(screen, buttons["back"], "Назад (R)", GREEN_BTN, GREEN_BTN_HOVER,
                mouse_pos, max_size=17, min_size=11)

    font_msg = get_font(15, True)
    lines = wrap_text(message, font_msg, cw, 4)
    for idx, line in enumerate(lines):
        screen.blit(font_msg.render(line, True, message_color), (x0, 808 + idx * 20))


def draw_post_game(screen, board, flipped, result_text, result_color, analysis_state,
                   mouse_pos, message, message_color, brilliant_square=None):
    screen.fill(BG_COLOR)
    last_move = board.peek() if board.move_stack else None
    draw_board(screen, board, flipped=flipped, last_move=last_move, brilliant_square=brilliant_square)
    overlay = make_layer(BOARD_SIZE, HEIGHT)
    overlay.fill((6, 16, 23, 36))
    screen.blit(overlay, (BOARD_X, 0))

    bg_x = SIDEBAR_X
    cw = sidebar_content_width()
    inner_w = cw - 25
    pygame.draw.rect(screen, SIDEBAR_COLOR, (bg_x, 0, SIDEBAR_W, HEIGHT))
    draw_divider(screen, mouse_pos)
    x0 = SIDEBAR_X + SIDEBAR_OX

    head = get_font(20, True).render("Партия окончена", True, (170, 170, 180))
    screen.blit(head, (x0 + (cw - head.get_width()) // 2, 44))
    title_rect = pygame.Rect(x0 - 9, 92, cw + 18, 86)
    draw_fitted_text(screen, result_text, title_rect, result_color, max_size=36, min_size=16)

    buttons = []
    btn_w, btn_h = cw, 54
    bx = x0
    by = 200
    specs = [
        ("review", "Разбор партии", GREEN_BTN, GREEN_BTN_HOVER),
        ("mistakes", "Перейти к ошибкам", lobby.CARD, lobby.HOVER),
        ("save_pgn", "Сохранить PGN", lobby.CARD, lobby.HOVER),
        ("copy_fen", "Копировать FEN", lobby.CARD, lobby.HOVER),
        ("rematch", "Сыграть ещё раз", lobby.CARD, lobby.HOVER),
        ("menu", "В главное меню", lobby.CARD, lobby.HOVER),
    ]
    for action, label, base, hover in specs:
        rect = pygame.Rect(bx, by, btn_w, btn_h)
        if action == "mistakes":
            if analysis_state.get("running"):
                label = f"Анализ... {analysis_state.get('progress', 0)}%"
                base, hover = (95, 55, 55), (95, 55, 55)
            elif analysis_state.get("done") and not analysis_state.get("blunders"):
                label = "Ошибок не найдено"
        draw_button(screen, rect, label, base, hover, mouse_pos, max_size=19, min_size=12)
        buttons.append((action, rect))
        by += btn_h + 12

    accuracy = analysis_state.get("accuracy", {}) or {}
    if analysis_state.get("done"):
        draw_eval_graph(screen, pygame.Rect(x0, 666, cw, 112), analysis_state.get("evals", []),
                        len(board.move_stack))
        w_acc, b_acc = accuracy.get("white"), accuracy.get("black")
        if w_acc is not None or b_acc is not None:
            acc = (f"Точность: белые {w_acc if w_acc is not None else '—'}% · "
                   f"чёрные {b_acc if b_acc is not None else '—'}%")
            surf = fit_text(acc, inner_w, 16, 11, bold=True).render(acc, True, (205, 205, 215))
            screen.blit(surf, (x0, by + 8))

    font_msg = get_font(15, True)
    lines = wrap_text(message, font_msg, cw, 4)
    for idx, line in enumerate(lines):
        screen.blit(font_msg.render(line, True, message_color), (x0, 808 + idx * 20))

    return buttons


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
def open_engine(path, *, timeout=5):
    """Keep Stockfish's UCI pipes, without a separate Windows console."""
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    return chess.engine.SimpleEngine.popen_uci(path, timeout=timeout, **options)


def find_engine_path():
    names = ["stockfish.exe", "stockfish"] if os.name == "nt" else ["stockfish"]
    if sys.platform == "darwin":
        machine = os.uname().machine.lower()
        arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
        names.insert(0, f"stockfish-macos-{arch}")
    for name in names:
        candidate = os.path.join(BASE_DIR, name)
        if os.path.isfile(candidate):
            return candidate
    return "stockfish"


def create_display(fullscreen, vsync=False):
    """Create native-resolution display and map logical UI onto it without bars."""
    if fullscreen:
        try:
            native_w, native_h = pygame.display.get_desktop_sizes()[0]
        except Exception:
            native_w, native_h = 0, 0
        if native_w <= 0 or native_h <= 0:
            native_w, native_h = 1920, 1080
        scale = min(native_h / 900.0, native_w / 1250.0)
        logical_w = max(1250, int(round(native_w / scale)))
        set_layout(logical_w, scale)
        size = (native_w, native_h)
        flags = pygame.FULLSCREEN
    else:
        w, h = pygame.display.get_desktop_sizes()[0]
        scale = min(1.0, w / 1250, (h - 90) / 900)
        set_layout(1250, scale)
        size = (round(1250 * scale), round(900 * scale))
        flags = 0

    raw = None
    modes = [{"flags": flags}, {}]
    if vsync:
        modes.insert(0, {"flags": flags | pygame.SCALED, "vsync": 1})
    for kwargs in modes:
        try:
            raw = pygame.display.set_mode(size, **kwargs)
            break
        except Exception:
            continue
    if raw is None:
        raw = pygame.display.set_mode(size)
    pygame.display.set_caption(f"ChessBot PRO {VERSION}")
    return Viewport(raw)


def get_ui_events():
    """Fetch pygame events and convert mouse coordinates to logical UI space."""
    events = pygame.event.get()
    if UI_SCALE == 1.0:
        return events
    converted = []
    for event in events:
        if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP,
                          pygame.MOUSEMOTION):
            data = dict(getattr(event, "dict", {}))
            data.pop("type", None)
            if "pos" in data:
                data["pos"] = (int(round(data["pos"][0] / UI_SCALE)),
                               int(round(data["pos"][1] / UI_SCALE)))
            if "rel" in data:
                data["rel"] = (int(round(data["rel"][0] / UI_SCALE)),
                               int(round(data["rel"][1] / UI_SCALE)))
            converted.append(pygame.event.Event(event.type, data))
        else:
            converted.append(event)
    return converted


def main():
    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    install_scaled_draw()
    orig_mouse_get_pos = pygame.mouse.get_pos

    def logical_mouse_pos():
        x, y = orig_mouse_get_pos()
        if UI_SCALE == 1.0:
            return (x, y)
        return (int(round(x / UI_SCALE)), int(round(y / UI_SCALE)))

    pygame.mouse.get_pos = logical_mouse_pos
    is_fullscreen = True
    screen = create_display(is_fullscreen, load_settings()["vsync"])
    clock = pygame.time.Clock()
    init_audio()

    engine = None
    try:
        while engine is None:
            engine_path = find_engine_path()
            try:
                if not os.path.isfile(engine_path):
                    engine_path = shutil.which(engine_path)
                if not engine_path:
                    raise FileNotFoundError("Stockfish")
                engine = open_engine(engine_path)
            except (OSError, TimeoutError, chess.engine.EngineError, ValueError) as exc:
                print(f"Ошибка запуска Stockfish ({engine_path}): {exc}")
                if not engine_error_dialog(screen, clock):
                    return
        run_session(screen, clock, engine, is_fullscreen)
    finally:
        if engine is not None:
            analysis_state["cancel"] = True
            for result in (bot_result, white_bot_result, review_result, hint_result, eval_result):
                result["gen"] += 1
            if engine_lock.acquire(timeout=.25):
                try:
                    engine.quit()
                except (OSError, TimeoutError, chess.engine.EngineError):
                    engine.close()
                finally:
                    engine_lock.release()
            else:
                engine.close()
        pygame.mouse.get_pos = orig_mouse_get_pos
        pygame.quit()


def engine_error_dialog(screen, clock):
    """Keep launch failures visible even when the game has no console."""
    while True:
        screen.fill(lobby.BG)
        draw_fitted_text(screen, "Не удалось запустить Stockfish",
                         (0, 318, WIDTH, 56), lobby.WHITE, 32)
        draw_fitted_text(screen, "Проверьте файл движка в папке ChessBot и права на запуск.",
                         (0, 392, WIDTH, 38), lobby.SUB, 19, bold=False)
        cancel, retry = lobby.dialog_rects(WIDTH)
        mouse = pygame.mouse.get_pos()
        draw_button(screen, cancel, "Закрыть", lobby.CARD, lobby.HOVER, mouse)
        draw_button(screen, retry, "Повторить", GREEN_BTN, GREEN_BTN_HOVER, mouse)
        pygame.display.flip()
        for event in get_ui_events():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_RETURN:
                    return True
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if retry.collidepoint(event.pos):
                    return True
                if cancel.collidepoint(event.pos):
                    return False
        clock.tick()


def apply_theme(settings):
    global WHITE_SQ, BLACK_SQ
    WHITE_SQ, BLACK_SQ = BOARD_THEMES[settings.get("board_theme", "jade")][1:]


def frame_limit(settings):
    limit = settings["fps_limit"]
    if settings["vsync"] and not getattr(pygame.display, "is_vsync", lambda: False)():
        # A software backend cannot synchronize swaps. Pace to the monitor instead.
        hz = getattr(pygame.display, "get_current_refresh_rate", lambda: 60)() or 60
        return min(limit or hz, hz)
    return limit


def run_session(screen, clock, engine, is_fullscreen):
    settings = load_settings()
    limit = frame_limit(settings)
    apply_theme(settings)
    flip_board = bool(settings.get("flip_board", False))
    adaptive_elo = clamp_elo(settings.get("adaptive_elo", 500))
    opponents = load_opponents()
    for opp in opponents:
        if opp.get("is_adaptive"):
            opp.update(adaptive_stats(adaptive_elo))
            opp["elo"] = adaptive_elo
            opp["name"] = f"Адаптивный ({adaptive_elo} ELO)"
    review_cache = {"key": None, "board": None}

    app_state = "MENU"
    selected_opponent = None
    selected_time_idx = 0
    selected_idx = menu_page = 0
    player = chess.WHITE
    rated = True
    history_floor = 0
    undo_history = []
    confirm = None
    orientation = flip_board

    def choice():
        return opponents[selected_idx] if selected_idx < len(opponents) else custom_opponent(settings)

    board = chess.Board()
    start_fen = board.fen()
    move_sans = []
    game_state = "PLAYER_TURN"

    time_limit = 0
    time_inc = 0
    white_time = 0.0
    black_time = 0.0
    paused = False
    last_tick = pygame.time.get_ticks()
    timeout_side = None
    resigned = False

    selected_square = None
    valid_moves = []
    inspect_square = None
    inspect_moves = []
    dragging = False
    drag_piece = None
    drag_from_sq = None
    drag_pos = (0, 0)
    drag_start_pos = (0, 0)
    sidebar_dragging = False
    sidebar_collapsed = False
    sidebar_cursor_we = False

    promotion_pending = False
    promotion_from_sq = None
    promotion_to_sq = None

    autoplay = False
    g_pressed = False
    j_pressed = False
    gj_triggered = False

    saved_arrows = []
    is_drawing_arrow = False
    arrow_start_sq = None
    arrow_end_sq = None

    anim_piece = None
    anim_start, anim_end, anim_pos = (0, 0), (0, 0), (0, 0)
    anim_progress = 0.0
    current_move = None
    current_move_san = ""
    current_is_capture = False

    queue_mode = False
    preview_board = chess.Board()
    move_queue = []

    review_index = 0
    review_thread = None
    review_gen = 0
    analysis_thread = None

    post_game_result = ""
    post_game_color = (255, 255, 255)
    post_game_pgn_result = "*"
    post_game_buttons = []

    eval_score = None
    brilliant_square = None
    eval_gen = 0
    eval_thread = None
    eval_pending = False
    hint_gen = 0
    hint_thread = None
    last_hint_request = -1

    settings_open = False
    settings_panel = None
    load_modal = False
    load_text = ""
    load_error = ""

    toast_text = ""
    toast_color = (255, 255, 255)
    toast_until = 0
    advice_text = "Сделайте ход, и я скажу, хорош ли он."
    advice_color = (255, 255, 255)

    def toast(text, color=(255, 255, 255), duration=3.0):
        nonlocal toast_text, toast_color, toast_until
        toast_text = text
        toast_color = color
        toast_until = pygame.time.get_ticks() + int(duration * 1000)

    def active_toast():
        return toast_text if pygame.time.get_ticks() < toast_until else ""

    def clear_hint():
        nonlocal hint_gen
        hint_gen += 1
        hint_result.update({"gen": hint_gen, "done": False, "move": None,
                            "score": None, "expires": 0, "shown": False})

    def cancel_analysis():
        nonlocal analysis_thread
        analysis_state["cancel"] = True
        analysis_state["token"] = int(analysis_state.get("token", 0)) + 1
        analysis_state["running"] = False
        analysis_thread = None

    def begin_analysis():
        nonlocal analysis_thread
        token = int(analysis_state.get("token", 0)) + 1
        analysis_state.update({
            "token": token, "error": False, "running": True, "done": False, "progress": 0,
            "annotations": {}, "blunders": [], "evals": [],
            "accuracy": {"white": None, "black": None}, "cancel": False,
        })
        analysis_thread = threading.Thread(
            target=background_analyse_game,
            args=(start_fen, list(board.move_stack), engine, token,
                  float(settings.get("analysis_time", 0.3))),
            daemon=True,
        )
        analysis_thread.start()

    def request_review():
        nonlocal review_gen, review_thread
        review_gen += 1
        gen = review_gen
        review_result.update({"done": False, "score": None, "best_move": None,
                              "index": review_index, "gen": gen})
        if analysis_state.get("done") and analysis_state.get("best_moves"):
            review_result.update(done=True, score=analysis_state["evals"][review_index],
                                 best_move=analysis_state["best_moves"][review_index])
            return
        temp = position_at(board, review_index)
        if temp.is_game_over():
            review_result.update(done=True, score={True: 10000, False: -10000, None: 0}[temp.outcome().winner])
            return
        review_thread = threading.Thread(
            target=background_review_analyse,
            args=(temp, engine, review_index, gen,
                  float(settings.get("analysis_time", 0.3))),
            daemon=True,
        )
        review_thread.start()

    def start_eval_request():
        nonlocal eval_gen, eval_thread, eval_pending
        eval_gen += 1
        gen = eval_gen
        eval_pending = False
        eval_result.update({"done": False, "gen": gen})
        eval_thread = threading.Thread(
            target=background_eval,
            args=(board.copy(), engine, gen, 0.15),
            daemon=True,
        )
        eval_thread.start()

    def start_hint_request():
        nonlocal hint_gen, hint_thread, last_hint_request
        if hint_thread and hint_thread.is_alive() and hint_gen == last_hint_request:
            return
        hint_gen += 1
        gen = hint_gen
        hint_result.update({"gen": gen, "done": False, "move": None, "score": None,
                            "expires": 0, "shown": False})
        hint_thread = threading.Thread(
            target=background_hint, args=(board.copy(), engine, gen), daemon=True)
        last_hint_request = gen
        hint_thread.start()

    def start_bot_turn():
        nonlocal game_state
        game_state = "BOT_THINKING"
        bot_result["gen"] += 1
        gen = bot_result["gen"]
        bot_result.update({"done": False, "move": None, "score": None})
        thread = threading.Thread(
            target=background_think,
            args=(board.copy(), engine, selected_opponent, gen, dict(settings),
                  (white_time if board.turn else black_time) if time_limit else None),
            daemon=True,
        )
        thread.start()

    def start_white_bot_turn():
        nonlocal game_state
        game_state = "WHITE_BOT_THINKING"
        white_bot_result["gen"] += 1
        gen = white_bot_result["gen"]
        white_bot_result.update({"done": False, "move": None})
        thread = threading.Thread(
            target=background_think,
            args=(board.copy(), engine, selected_opponent, gen, dict(settings),
                  (white_time if board.turn else black_time) if time_limit else None, True),
            daemon=True,
        )
        thread.start()

    def begin_game(opponent, custom_board=None, loaded_start_fen=None, loaded_sans=None):
        nonlocal app_state, board, start_fen, move_sans, selected_opponent
        nonlocal game_state, time_limit, time_inc, white_time, black_time
        nonlocal paused, timeout_side, resigned, selected_square, valid_moves
        nonlocal inspect_square, inspect_moves, dragging, drag_piece, drag_from_sq
        nonlocal drag_pos, drag_start_pos, promotion_pending, promotion_from_sq
        nonlocal promotion_to_sq, autoplay, g_pressed, j_pressed, gj_triggered
        nonlocal saved_arrows, is_drawing_arrow, arrow_start_sq, arrow_end_sq
        nonlocal anim_piece, anim_start, anim_end, anim_pos, anim_progress
        nonlocal current_move, current_move_san, current_is_capture
        nonlocal queue_mode, preview_board, move_queue, post_game_result
        nonlocal post_game_color, post_game_pgn_result
        nonlocal eval_score, eval_pending, load_modal, load_text, load_error
        nonlocal settings_open, review_index, review_gen, review_thread
        nonlocal analysis_thread, advice_text, advice_color, eval_gen
        nonlocal toast_text, toast_color, toast_until, brilliant_square

        nonlocal history_floor, rated, flip_board, confirm, sidebar_collapsed
        selected_opponent = dict(opponent)
        rated = custom_board is None
        flip_board = orientation != (player == chess.BLACK)
        confirm = None
        sidebar_collapsed = False
        set_board_offset(False)
        undo_history.clear()
        if custom_board is None:
            board = chess.Board()
            start_fen = board.fen()
            move_sans = []
        else:
            board = custom_board.copy()
            start_fen = loaded_start_fen or board.fen()
            move_sans = list(loaded_sans or [])
        history_floor = len(board.move_stack)

        selected_square = None
        valid_moves = []
        inspect_square = None
        inspect_moves = []
        dragging = False
        drag_piece = None
        drag_from_sq = None
        drag_pos = (0, 0)
        drag_start_pos = (0, 0)
        promotion_pending = False
        promotion_from_sq = None
        promotion_to_sq = None
        saved_arrows = []
        is_drawing_arrow = False
        arrow_start_sq = None
        arrow_end_sq = None
        anim_piece = None
        anim_start, anim_end, anim_pos = (0, 0), (0, 0), (0, 0)
        anim_progress = 0.0
        current_move = None
        current_move_san = ""
        current_is_capture = False
        queue_mode = False
        preview_board = board.copy()
        move_queue = []
        paused = False
        timeout_side = None
        resigned = False
        autoplay = False
        g_pressed = False
        j_pressed = False
        gj_triggered = False

        opt = TIME_OPTIONS[selected_time_idx]
        time_limit = int(opt.get("seconds", 0))
        time_inc = int(opt.get("inc", 0))
        white_time = float(time_limit)
        black_time = float(time_limit)

        post_game_result = ""
        post_game_color = (255, 255, 255)
        post_game_pgn_result = "*"
        eval_score = None
        brilliant_square = None
        eval_pending = True
        eval_gen += 1
        eval_result.update({"gen": eval_gen, "done": False, "score": None})
        clear_hint()

        bot_result["gen"] += 1
        bot_result.update({"done": False, "move": None, "score": None})
        white_bot_result["gen"] += 1
        white_bot_result.update({"done": False, "move": None})

        review_gen += 1
        review_result.update({"done": False, "score": None, "best_move": None,
                              "index": -1, "gen": review_gen})
        review_thread = None
        review_index = 0
        review_cache["key"] = None
        review_cache["board"] = None

        analysis_state["cancel"] = True
        analysis_state["token"] = int(analysis_state.get("token", 0)) + 1
        analysis_state.update({"running": False, "error": False, "done": False, "progress": 0,
                               "annotations": {}, "blunders": [], "evals": [],
                               "accuracy": {"white": None, "black": None}})
        analysis_thread = None

        settings_open = False
        load_modal = False
        load_text = ""
        load_error = ""
        toast_text = ""
        toast_until = 0
        advice_text = f"Игра против: {opponent.get('name', 'Бот')}"
        advice_color = (255, 255, 255)
        app_state = "PLAYING"
        if board.is_game_over():
            game_state = "GAME_OVER"
        elif board.turn != player:
            start_bot_turn()
        else:
            game_state = "PLAYER_TURN"

    def undo_move():
        nonlocal board, move_sans, game_state, selected_square, valid_moves
        nonlocal inspect_square, inspect_moves, dragging, drag_piece, drag_from_sq
        nonlocal anim_piece, anim_progress, current_move, promotion_pending
        nonlocal brilliant_square
        nonlocal promotion_from_sq, promotion_to_sq, paused, timeout_side
        nonlocal resigned, eval_pending
        if autoplay or queue_mode or promotion_pending:
            return
        if game_state not in ("PLAYER_TURN", "BOT_THINKING"):
            return
        nonlocal white_time, black_time, eval_score, advice_text
        count = undo_count(board, player, history_floor)
        if not count:
            toast("Нет ходов для отмены")
            return
        bot_result["gen"] += 1
        bot_result.update({"done": False, "move": None, "score": None})
        for _ in range(count):
            board.pop()
            move_sans.pop()
            white_time, black_time, brilliant_square = undo_history.pop()
        move_queue.clear()
        saved_arrows.clear()
        eval_score = None
        advice_text = "Ваш ход"
        selected_square = None
        valid_moves = []
        inspect_square = None
        inspect_moves = []
        dragging = False
        drag_piece = None
        drag_from_sq = None
        anim_piece = None
        anim_progress = 0.0
        current_move = None
        promotion_pending = False
        promotion_from_sq = None
        promotion_to_sq = None
        paused = False
        timeout_side = None
        resigned = False
        clear_hint()
        eval_pending = True
        toast("Ход отменён", (200, 200, 220), 2.0)
        if board.turn != player:
            start_bot_turn()
        else:
            game_state = "PLAYER_TURN"

    def persist(changes):
        nonlocal settings
        try:
            settings = save_settings(changes)
            return True
        except (OSError, ValueError):
            settings.update(changes)
            toast("Не удалось записать settings.json. Изменения действуют до выхода", ANN_BLUNDER, 5)
            return False

    def toggle_flip():
        nonlocal flip_board, settings
        flip_board = not flip_board
        nonlocal orientation
        orientation = flip_board != (player == chess.BLACK)
        if not persist({"flip_board": orientation}):
            return
        toast("Доска перевёрнута" if flip_board else "Обычная ориентация доски",
              (200, 220, 255), 1.5)

    def copy_current_fen():
        fen = (position_at(board, review_index) if app_state == "REVIEW" else board).fen()
        ok = copy_to_clipboard(fen)
        if ok:
            toast("FEN скопирован в буфер обмена", (160, 220, 255), 2.5)
        else:
            toast(f"FEN: {fen}", (160, 220, 255), 4.0)

    def save_current_pgn(result=None):
        if result is None:
            if app_state in ("POST_GAME", "REVIEW") and post_game_pgn_result:
                result = post_game_pgn_result
            else:
                result = "*"
        black_name = selected_opponent.get("name", "ChessBot") if selected_opponent else "ChessBot"
        try:
            path = save_pgn_file(start_fen, list(board.move_stack), result,
                                 *(("Игрок", black_name) if player else (black_name, "Игрок")))
            rel = os.path.relpath(path, BASE_DIR)
            toast(f"PGN сохранён: {rel}", (120, 235, 140), 4.0)
        except Exception as exc:
            toast(f"Ошибка сохранения PGN: {exc}", (255, 110, 110), 4.0)

    # ---- Frame loop ----
    while True:
        frame_start = time.perf_counter()
        current_ticks = pygame.time.get_ticks()
        elapsed_seconds = max(0, current_ticks - last_tick) / 1000.0
        dt = min(0.1, elapsed_seconds)
        last_tick = current_ticks

        if (app_state == "PLAYING" and time_limit > 0 and not paused
                and game_state not in ("GAME_OVER", "ANIMATING_PLAYER",
                                       "ANIMATING_BOT", "QUEUE_ANIMATING")
                and not confirm):
            clock_side = player if queue_mode else board.turn
            if clock_side == chess.WHITE:
                white_time -= elapsed_seconds
                if white_time <= 0:
                    white_time = 0
                    timeout_side = chess.WHITE
                    game_state = "GAME_OVER"
                    bot_result["gen"] += 1
                    white_bot_result["gen"] += 1
                    clear_hint()
            else:
                black_time -= elapsed_seconds
                if black_time <= 0:
                    black_time = 0
                    timeout_side = chess.BLACK
                    game_state = "GAME_OVER"
                    bot_result["gen"] += 1
                    white_bot_result["gen"] += 1
                    clear_hint()

        menu_opp_buttons, menu_time_buttons, menu_action_buttons = [], [], {}
        if app_state == "MENU":
            menu_opp_buttons, menu_time_buttons, menu_action_buttons = draw_menu(
                screen, opponents, settings, selected_time_idx, pygame.mouse.get_pos(),
                selected_idx, player, menu_page)

        for event in get_ui_events():
            if event.type == pygame.QUIT:
                cancel_analysis()
                sys.exit(0)

            if event.type == pygame.KEYUP and event.key in (pygame.K_g, pygame.K_j):
                if event.key == pygame.K_g:
                    g_pressed = False
                else:
                    j_pressed = False
                gj_triggered = False
                continue
            if event.type == pygame.WINDOWFOCUSLOST and app_state == "PLAYING":
                dragging = sidebar_dragging = is_drawing_arrow = False
                g_pressed = j_pressed = gj_triggered = False
                if queue_mode:
                    move_queue.clear()
                    queue_mode = False
                    selected_square = None
                    valid_moves = []
                continue

            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                is_fullscreen = not is_fullscreen
                screen = create_display(is_fullscreen, settings["vsync"])
                limit = frame_limit(settings)
                set_board_offset(sidebar_collapsed)
                if settings_open:
                    settings_panel = SettingsPanel(settings_panel.values(), ((WIDTH - 820) // 2, 30, 820, 840))
                    settings_panel.initial = dict(settings)
                continue

            if app_state == "PLAYING" and game_state == "GAME_OVER":
                continue
            if app_state == "PLAYING" and confirm:
                cancel, accept = lobby.dialog_rects(WIDTH)
                click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                if ((event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)
                        or (click and cancel.collidepoint(event.pos))):
                    confirm = None
                elif click and accept.collidepoint(event.pos):
                    bot_result["gen"] += 1
                    white_bot_result["gen"] += 1
                    clear_hint()
                    if confirm == "resign":
                        resigned = True
                        game_state = "GAME_OVER"
                    else:
                        app_state = "MENU"
                    confirm = None
                continue
            if app_state == "PLAYING" and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not promotion_pending:
                if queue_mode:
                    queue_mode = False
                    move_queue.clear()
                    selected_square = None
                    valid_moves = []
                else:
                    dragging = sidebar_dragging = is_drawing_arrow = False
                    confirm = "menu"
                continue
            if app_state == "PLAYING" and paused:
                if ((event.type == pygame.KEYDOWN and event.key == pygame.K_p)
                        or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                            and not sidebar_collapsed and get_play_buttons()["pause"].collidepoint(event.pos))):
                    paused = False
                    toast("Партия продолжена")
                continue

            # Settings modal captures all input.
            if app_state == "MENU" and settings_open and settings_panel is not None:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    settings_open = False
                    continue
                action = settings_panel.handle_event(event)
                if action == "save":
                    changes = settings_panel.changes()
                    saved = persist(changes)
                    if "vsync" in changes:
                        screen = create_display(is_fullscreen, settings["vsync"])
                    limit = frame_limit(settings)
                    orientation = settings["flip_board"]
                    apply_theme(settings)
                    settings_open = False
                    if saved and settings["vsync"] and not getattr(pygame.display, "is_vsync", lambda: False)():
                        toast("V-Sync недоступен. Используется лимит по частоте экрана", lobby.SUB, 4)
                    elif saved:
                        toast("Настройки сохранены", (130, 235, 140), 2.0)
                elif action == "cancel":
                    settings_open = False
                continue

            # PGN/FEN load modal captures all input.
            if app_state == "MENU" and load_modal:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        load_modal = False
                        load_error = ""
                    elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        try:
                            loaded_board, loaded_fen, loaded_sans = parse_position_input(load_text)
                            opponent = choice()
                            begin_game(opponent, loaded_board, loaded_fen, loaded_sans)
                            toast(f"Загружена позиция ({'PGN' if loaded_sans else 'FEN'})",
                                  (130, 235, 140), 2.5)
                        except Exception as exc:
                            load_error = str(exc)
                    elif event.key == pygame.K_BACKSPACE:
                        load_text = load_text[:-1]
                        load_error = ""
                    elif event.key == pygame.K_v and (event.mod & CTRL_MODS):
                        paste = get_clipboard_text()
                        if paste:
                            if len(load_text) + len(paste) > 20000:
                                load_error = "Слишком длинная запись. Предел 20 000 символов"
                            else:
                                load_text += paste
                                load_error = ""
                    elif event.unicode and event.unicode.isprintable() and not (
                            event.mod & (CTRL_MODS | pygame.KMOD_ALT)):
                        if len(load_text) < 20000:
                            load_text += event.unicode
                        load_error = ""
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    panel = pygame.Rect((WIDTH - 690) // 2, 230, 690, 385)
                    load_btn = pygame.Rect(panel.centerx - 150, panel.bottom - 58, 140, 42)
                    cancel_btn = pygame.Rect(panel.centerx + 10, panel.bottom - 58, 140, 42)
                    if load_btn.collidepoint(event.pos):
                        try:
                            loaded_board, loaded_fen, loaded_sans = parse_position_input(load_text)
                            opponent = choice()
                            begin_game(opponent, loaded_board, loaded_fen, loaded_sans)
                            toast(f"Загружена позиция ({'PGN' if loaded_sans else 'FEN'})",
                                  (130, 235, 140), 2.5)
                        except Exception as exc:
                            load_error = str(exc)
                    elif cancel_btn.collidepoint(event.pos):
                        load_modal = False
                        load_error = ""
                continue

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE and app_state == "PLAYING" and promotion_pending:
                    promotion_pending = False
                    promotion_from_sq = None
                    promotion_to_sq = None
                    selected_square = None
                    valid_moves = []
                    dragging = False
                    drag_piece = None
                    drag_from_sq = None
                    continue

                if app_state == "MENU":
                    if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        begin_game(choice())
                    continue

                if app_state == "REVIEW":
                    if event.key == pygame.K_f:
                        toggle_flip()
                    elif event.key in (pygame.K_r, pygame.K_ESCAPE):
                        app_state = "POST_GAME"
                    elif event.key == pygame.K_LEFT and review_index > 0:
                        review_index -= 1
                        request_review()
                    elif event.key == pygame.K_RIGHT and review_index < len(board.move_stack):
                        review_index += 1
                        request_review()
                    elif event.key == pygame.K_HOME:
                        review_index = 0
                        request_review()
                    elif event.key == pygame.K_END:
                        review_index = len(board.move_stack)
                        request_review()
                    elif event.key == pygame.K_c and not (event.mod & CTRL_MODS):
                        copy_current_fen()
                    elif event.key == pygame.K_s and (event.mod & CTRL_MODS):
                        save_current_pgn()
                    continue

                if app_state == "POST_GAME":
                    if event.key == pygame.K_ESCAPE:
                        cancel_analysis()
                        app_state = "MENU"
                    elif event.key == pygame.K_s and (event.mod & CTRL_MODS):
                        save_current_pgn(post_game_pgn_result)
                    elif event.key == pygame.K_c and not (event.mod & CTRL_MODS):
                        copy_current_fen()
                    continue

                if app_state == "PLAYING":
                    if event.key == pygame.K_g:
                        g_pressed = True
                    elif event.key == pygame.K_j:
                        j_pressed = True
                    if g_pressed and j_pressed and not gj_triggered and not (queue_mode or promotion_pending):
                        gj_triggered = True
                        autoplay = not autoplay
                        if autoplay:
                            rated = False
                            move_queue.clear()
                            dragging = False
                            clear_hint()
                            advice_text = "АВТО-ИГРА ВКЛ (G+J)"
                            advice_color = AUTO_COLOR
                            selected_square = None
                            valid_moves = []
                            inspect_square = None
                            inspect_moves = []
                            toast("Авто-игра включена", AUTO_COLOR, 2.0)
                        else:
                            advice_text = "Авто-игра ВЫКЛ"
                            advice_color = (255, 255, 255)
                            white_bot_result["gen"] += 1
                            if game_state == "WHITE_BOT_THINKING":
                                game_state = "PLAYER_TURN"
                            toast("Авто-игра выключена", (220, 220, 220), 2.0)
                    if event.key == pygame.K_u and not promotion_pending:
                        undo_move()
                    elif event.key == pygame.K_h and not promotion_pending:
                        if game_state == "PLAYER_TURN" and not autoplay and not queue_mode:
                            start_hint_request()
                            toast("Думаю над подсказкой...", (180, 220, 255), 2.0)
                    elif event.key == pygame.K_p and not (queue_mode or promotion_pending):
                        dragging = sidebar_dragging = is_drawing_arrow = False
                        paused = True
                        toast("Пауза" if paused else "Таймер продолжает идти",
                              (255, 190, 90), 1.5)
                    elif event.key == pygame.K_f:
                        toggle_flip()
                    elif event.key == pygame.K_c and not (event.mod & CTRL_MODS):
                        copy_current_fen()
                    elif event.key == pygame.K_s and (event.mod & CTRL_MODS):
                        save_current_pgn()
                    continue

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if (event.button == 1 and app_state in ("PLAYING", "REVIEW", "POST_GAME")
                        and panel_toggle_rect().collidepoint(event.pos)):
                    sidebar_collapsed = not sidebar_collapsed
                    sidebar_dragging = False
                    set_board_offset(sidebar_collapsed)
                    continue
                if (event.button == 1 and app_state in ("PLAYING", "REVIEW", "POST_GAME")
                        and not sidebar_collapsed
                        and abs(event.pos[0] - SIDEBAR_X) <= 7):
                    sidebar_dragging = True
                    continue
                if app_state == "MENU":
                    if event.button == 1:
                        handled = False
                        for rect, idx in menu_time_buttons:
                            if rect.collidepoint(event.pos):
                                selected_time_idx = idx
                                handled = True
                                break
                        if handled:
                            continue
                        if menu_action_buttons.get("settings", pygame.Rect(0, 0, 0, 0)).collidepoint(event.pos):
                            settings_panel = SettingsPanel(settings, pygame.Rect((WIDTH - 820) // 2, 30, 820, 840))
                            settings_open = True
                            continue
                        if menu_action_buttons.get("load", pygame.Rect(0, 0, 0, 0)).collidepoint(event.pos):
                            load_modal = True
                            load_text = ""
                            load_error = ""
                            continue
                        action = next((name for name, rect in menu_action_buttons.items()
                                       if rect.collidepoint(event.pos)), None)
                        if action == "start":
                            begin_game(choice())
                        elif action in ("white", "black"):
                            player = action == "white"
                        elif action in ("next", "prev"):
                            pages = math.ceil(len(opponents) / lobby.PAGE)
                            menu_page = (menu_page + (1 if action == "next" else -1)) % pages
                        for i, (rect, opp) in enumerate(menu_opp_buttons):
                            if rect.collidepoint(event.pos):
                                selected_idx = len(opponents) if opp.get("is_custom") else menu_page * lobby.PAGE + i
                                break
                    continue

                if app_state == "POST_GAME":
                    if event.button == 1:
                        for action, rect in post_game_buttons:
                            if not rect.collidepoint(event.pos):
                                continue
                            if action == "review":
                                app_state = "REVIEW"
                                review_index = len(board.move_stack)
                                request_review()
                            elif action == "mistakes":
                                if analysis_state.get("running"):
                                    toast("Анализ ещё идёт...", (255, 190, 90), 2.0)
                                else:
                                    if not analysis_state.get("done"):
                                        begin_analysis()
                                    app_state = "REVIEW"
                                    if analysis_state.get("blunders"):
                                        review_index = analysis_state["blunders"][0] + 1
                                    else:
                                        review_index = len(board.move_stack)
                                    request_review()
                            elif action == "rematch":
                                begin_game(choice())
                            elif action == "save_pgn":
                                save_current_pgn(post_game_pgn_result)
                            elif action == "copy_fen":
                                copy_current_fen()
                            elif action == "menu":
                                cancel_analysis()
                                app_state = "MENU"
                            break
                    continue

                if app_state == "REVIEW":
                    if event.button == 1:
                        if sidebar_collapsed:
                            continue
                        buttons = get_review_buttons()
                        if buttons["back"].collidepoint(event.pos):
                            app_state = "POST_GAME"
                            review_gen += 1
                            review_result.update({"done": False, "gen": review_gen})
                            continue
                        if buttons["menu"].collidepoint(event.pos):
                            cancel_analysis()
                            app_state = "MENU"
                            continue
                        if buttons["toggle_analysis"].collidepoint(event.pos):
                            if analysis_state.get("running"):
                                cancel_analysis()
                                toast("Анализ остановлен", (255, 190, 90), 2.0)
                            else:
                                begin_analysis()
                                toast("Анализ запущен", (160, 220, 255), 2.0)
                            continue
                        if buttons["next_mistake"].collidepoint(event.pos):
                            blunders = analysis_state.get("blunders", [])
                            if not analysis_state.get("running") and not analysis_state.get("done"):
                                begin_analysis()
                            elif analysis_state.get("running") and not blunders:
                                toast("Анализ ещё идёт...", (255, 190, 90), 2.0)
                            elif blunders:
                                targets = [b + 1 for b in blunders if b + 1 > review_index]
                                review_index = targets[0] if targets else blunders[0] + 1
                                request_review()
                            else:
                                toast("Ошибок не найдено", (130, 235, 140), 2.0)
                            continue
                        graph = pygame.Rect(SIDEBAR_X + SIDEBAR_OX + 25, 458,
                                            sidebar_content_width() - 25, 86)
                        if analysis_state.get("done") and graph.collidepoint(event.pos):
                            ratio = (event.pos[0] - graph.left - 6) / (graph.width - 12)
                            review_index = round(max(0, min(1, ratio)) * len(board.move_stack))
                            request_review()
                            continue
                        # Click on a move row.
                        if event.pos[0] >= SIDEBAR_X and REVIEW_MOVES_Y <= event.pos[1] < REVIEW_MOVES_Y + REVIEW_VISIBLE * REVIEW_ROW_H:
                            total = len(move_sans)
                            rows = list(move_rows(total, board.ply() - total, review_index, REVIEW_VISIBLE))
                            row = (event.pos[1] - REVIEW_MOVES_Y) // REVIEW_ROW_H
                            if row < len(rows):
                                _, white, black = rows[row]
                                split_x = SIDEBAR_X + SIDEBAR_OX + 56 + (sidebar_content_width() - 56) // 2
                                idx = white if event.pos[0] < split_x else black
                                if 0 <= idx < total:
                                    review_index = idx + 1
                                    request_review()
                    continue

                if app_state == "PLAYING":
                    x, y = event.pos
                    # Promotion menu owns board clicks.
                    if promotion_pending:
                        if event.button == 1:
                            for rect, piece_type in get_promotion_buttons():
                                if rect.collidepoint(event.pos):
                                    move = chess.Move(promotion_from_sq, promotion_to_sq,
                                                      promotion=piece_type)
                                    if move in board.legal_moves:
                                        promotion_pending = False
                                        selected_square = None
                                        valid_moves = []
                                        dragging = False
                                        drag_piece = None
                                        drag_from_sq = None
                                        clear_hint()
                                        anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                                            board, move, flip_board)
                                        current_move = move
                                        anim_pos = anim_start
                                        anim_progress = 0.0
                                        game_state = "ANIMATING_PLAYER"
                                    break
                        continue

                    # Sidebar buttons.
                    if event.button == 1 and x >= SIDEBAR_X and not sidebar_collapsed:
                        if queue_mode:
                            continue
                        buttons = get_play_buttons()
                        if buttons["menu"].collidepoint(event.pos):
                            confirm = "menu"
                        elif buttons["undo"].collidepoint(event.pos):
                            undo_move()
                        elif buttons["hint"].collidepoint(event.pos):
                            if game_state == "PLAYER_TURN" and not autoplay and not queue_mode:
                                start_hint_request()
                                toast("Думаю над подсказкой...", (180, 220, 255), 2.0)
                        elif buttons["pause"].collidepoint(event.pos):
                            paused = not paused
                            toast("Пауза" if paused else "Таймер продолжает идти",
                                  (255, 190, 90), 1.5)
                        elif buttons["flip"].collidepoint(event.pos):
                            toggle_flip()
                        elif buttons["fen"].collidepoint(event.pos):
                            copy_current_fen()
                        elif buttons["pgn"].collidepoint(event.pos):
                            save_current_pgn()
                        elif buttons["resign"].collidepoint(event.pos):
                            if (not board.is_game_over() and not autoplay and not queue_mode
                                    and game_state not in ("GAME_OVER",)):
                                confirm = "resign"
                        continue

                    # Build a conditional line. The opponent still chooses every reply.
                    if event.button == 2 and game_state in ("PLAYER_TURN", "BOT_THINKING") and not autoplay:
                        queue_mode = True
                        preview_board = board.copy()
                        move_queue = []
                        dragging = False
                        selected_square = None
                        valid_moves = []
                        inspect_moves = []
                        clear_hint()
                        continue

                    if event.button == 3 and not queue_mode:
                        if 0 <= y < BOARD_SIZE and BOARD_X <= x < BOARD_X + BOARD_SIZE:
                            arrow_start_sq = xy_sq(x, y, flip_board)
                            arrow_end_sq = arrow_start_sq
                            is_drawing_arrow = True
                        continue

                    if event.button == 1:
                        if 0 <= y < BOARD_SIZE and BOARD_X <= x < BOARD_X + BOARD_SIZE:
                            square = xy_sq(x, y, flip_board)

                            if queue_mode:
                                current_b = preview_board
                                if current_b.is_game_over():
                                    continue
                                if selected_square is None:
                                    if (current_b.piece_at(square)
                                            and current_b.piece_at(square).color == current_b.turn):
                                        selected_square = square
                                        valid_moves = get_moves_for_square(current_b, square)
                                else:
                                    possible = [m for m in valid_moves if m.to_square == square]
                                    if possible:
                                        move = possible[0]
                                        pc = current_b.piece_at(move.from_square)
                                        if (pc and pc.piece_type == chess.PAWN
                                                and move.promotion):
                                            move = next((m for m in possible
                                                         if m.promotion == chess.QUEEN), move)
                                        try:
                                            preview_board.push(move)
                                            move_queue.append(move)
                                        except Exception:
                                            pass
                                        selected_square = None
                                        valid_moves = []
                                    else:
                                        if (current_b.piece_at(square)
                                                and current_b.piece_at(square).color == current_b.turn):
                                            selected_square = square
                                            valid_moves = get_moves_for_square(current_b, square)
                                        else:
                                            selected_square = None
                                            valid_moves = []
                                continue

                            if game_state == "PLAYER_TURN" and not autoplay:
                                saved_arrows = []
                                inspect_square = None
                                inspect_moves = []
                                if selected_square is None:
                                    piece = board.piece_at(square)
                                    if piece and piece.color == player:
                                        selected_square = square
                                        valid_moves = get_moves_for_square(board, square)
                                        dragging = True
                                        drag_piece = piece
                                        drag_from_sq = square
                                        drag_pos = (x, y)
                                        drag_start_pos = (x, y)
                                    elif piece and piece.color != player:
                                        inspect_square = square
                                        inspect_moves = get_moves_for_square(board, square, True)
                                else:
                                    possible = [m for m in valid_moves if m.to_square == square]
                                    if possible:
                                        move = possible[0]
                                        if (board.piece_at(move.from_square).piece_type == chess.PAWN
                                                and move.promotion):
                                            promotion_pending = True
                                            promotion_from_sq = move.from_square
                                            promotion_to_sq = square
                                            dragging = False
                                        else:
                                            clear_hint()
                                            anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                                                board, move, flip_board)
                                            current_move = move
                                            anim_pos = anim_start
                                            anim_progress = 0.0
                                            game_state = "ANIMATING_PLAYER"
                                            selected_square = None
                                            valid_moves = []
                                            dragging = False
                                    else:
                                        piece = board.piece_at(square)
                                        if piece and piece.color == player:
                                            selected_square = square
                                            valid_moves = get_moves_for_square(board, square)
                                            dragging = True
                                            drag_piece = piece
                                            drag_from_sq = square
                                            drag_pos = (x, y)
                                            drag_start_pos = (x, y)
                                        elif piece and piece.color != player:
                                            selected_square = None
                                            valid_moves = []
                                            inspect_square = square
                                            inspect_moves = get_moves_for_square(board, square, True)
                                        else:
                                            selected_square = None
                                            valid_moves = []
                        continue

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and sidebar_dragging:
                    sidebar_dragging = False
                    set_board_size(event.pos[0])
                    continue
                if app_state == "PLAYING":
                    if event.button == 2 and queue_mode:
                        queue_mode = False
                        selected_square = None
                        valid_moves = []
                        if move_queue and board.turn == player:
                            first = move_queue.pop(0)
                            if first in board.legal_moves:
                                clear_hint()
                                anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                                    board, first, flip_board)
                                current_move = first
                                anim_pos = anim_start
                                anim_progress = 0.0
                                game_state = "QUEUE_ANIMATING"
                            else:
                                move_queue = []
                                selected_square = None
                                valid_moves = []
                        else:
                            selected_square = None
                            valid_moves = []

                    if event.button == 3 and is_drawing_arrow:
                        is_drawing_arrow = False
                        if (arrow_start_sq is not None and arrow_end_sq is not None
                                and arrow_start_sq != arrow_end_sq):
                            saved_arrows.append((arrow_start_sq, arrow_end_sq))
                        arrow_start_sq = None
                        arrow_end_sq = None

                    elif event.button == 1 and dragging and not paused and not confirm and game_state == "PLAYER_TURN":
                        dragging = False
                        dx = event.pos[0] - drag_start_pos[0]
                        dy = event.pos[1] - drag_start_pos[1]
                        drag_piece = None
                        if math.hypot(dx, dy) < 10:
                            drag_from_sq = None
                        else:
                            x, y = event.pos
                            if 0 <= y < BOARD_SIZE and BOARD_X <= x < BOARD_X + BOARD_SIZE:
                                target_square = xy_sq(x, y, flip_board)
                                move = next((m for m in valid_moves
                                             if m.to_square == target_square), None)
                                if move:
                                    pc = board.piece_at(drag_from_sq) if drag_from_sq is not None else None
                                    if (pc and pc.piece_type == chess.PAWN
                                            and move.promotion):
                                        promotion_pending = True
                                        promotion_from_sq = drag_from_sq
                                        promotion_to_sq = target_square
                                        selected_square = None
                                        valid_moves = []
                                    else:
                                        clear_hint()
                                        anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                                            board, move, flip_board)
                                        current_move = move
                                        anim_pos = anim_start
                                        anim_progress = 0.0
                                        game_state = "ANIMATING_PLAYER"
                                        selected_square = None
                                        valid_moves = []
                                else:
                                    selected_square = None
                                    valid_moves = []
                            else:
                                selected_square = None
                                valid_moves = []
                            drag_from_sq = None

            elif event.type == pygame.MOUSEMOTION:
                if sidebar_dragging:
                    set_board_size(event.pos[0])
                    continue
                if app_state == "PLAYING":
                    if is_drawing_arrow:
                        x, y = event.pos
                        arrow_end_sq = xy_sq(x, y, flip_board)
                    if dragging:
                        drag_pos = event.pos

        # ---- State logic ----
        if app_state == "PLAYING" and (game_state == "GAME_OVER" or not (paused or confirm or queue_mode)):
            if (autoplay and game_state == "PLAYER_TURN" and not board.is_game_over()
                    and not promotion_pending and not queue_mode):
                start_white_bot_turn()

            elif game_state == "WHITE_BOT_THINKING":
                if white_bot_result.get("done"):
                    move = white_bot_result.get("move")
                    if not (move and move in board.legal_moves) and not board.is_game_over():
                        legal = list(board.legal_moves)
                        if legal:
                            move = random.choice(legal)
                            toast("Движок не ответил — выбран случайный ход",
                                  (255, 190, 90), 2.0)
                    if move and move in board.legal_moves:
                        anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                            board, move, flip_board)
                        current_move = move
                        anim_pos = anim_start
                        anim_progress = 0.0
                        game_state = "ANIMATING_PLAYER"
                    else:
                        game_state = "GAME_OVER"

            elif game_state == "BOT_THINKING":
                if bot_result.get("done"):
                    if bot_result.get("score") is not None:
                        score = bot_result["score"]
                        eval_score = score
                        score = score if player else -score
                        if score < -150:
                            advice_text, advice_color = "Плохая позиция. Защищайтесь!", (255, 100, 100)
                        elif score > 150:
                            advice_text, advice_color = "Отличная позиция! Вы побеждаете.", (100, 255, 100)
                        else:
                            advice_text, advice_color = "Равная игра.", (255, 255, 255)
                    move = bot_result.get("move")
                    if not (move and move in board.legal_moves) and not board.is_game_over():
                        legal = list(board.legal_moves)
                        if legal:
                            move = random.choice(legal)
                            toast("Движок не ответил — выбран случайный ход",
                                  (255, 190, 90), 2.0)
                    if move and move in board.legal_moves:
                        anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                            board, move, flip_board)
                        current_move = move
                        anim_pos = anim_start
                        anim_progress = 0.0
                        game_state = "ANIMATING_BOT"
                    else:
                        game_state = "GAME_OVER"

            elif game_state in ("ANIMATING_PLAYER", "ANIMATING_BOT", "QUEUE_ANIMATING"):
                anim_start = sq_xy(current_move.from_square, flip_board)
                anim_end = sq_xy(current_move.to_square, flip_board)
                anim_progress = min(1.0, anim_progress + dt / 0.19)
                anim_pos = (
                    anim_start[0] + (anim_end[0] - anim_start[0]) * anim_progress,
                    anim_start[1] + (anim_end[1] - anim_start[1]) * anim_progress,
                )
                if anim_progress >= 1.0 and current_move is not None:
                    mover_color = board.turn
                    move_to_push = current_move
                    capture = current_is_capture
                    pre_board = board
                    was_brilliant = False
                    if (mover_color == player and game_state == "ANIMATING_PLAYER"
                            and not autoplay and not queue_mode
                            and (eval_score is None or (eval_score if player else -eval_score) >= -100)
                            and is_brilliant_move(pre_board, move_to_push)):
                        was_brilliant = True
                    undo_history.append((white_time, black_time, brilliant_square))
                    board.push(move_to_push)
                    move_sans.append(current_move_san)
                    eval_score = None
                    eval_gen += 1
                    eval_result.update(gen=eval_gen, done=False, score=None)
                    # The award belongs to the player's last completed move,
                    # even when the opponent immediately takes the sacrifice.
                    if mover_color == player:
                        brilliant_square = move_to_push.to_square if was_brilliant else None
                    if time_limit > 0 and time_inc > 0:
                        if mover_color == chess.WHITE:
                            white_time = min(5999.0, white_time + time_inc)
                        else:
                            black_time = min(5999.0, black_time + time_inc)
                    anim_piece = None
                    current_move = None
                    clear_hint()
                    if board.is_game_over():
                        play_sound("end", settings)
                    elif board.is_check():
                        play_sound("check", settings)
                    elif capture:
                        play_sound("capture", settings)
                    else:
                        play_sound("move", settings)

                    if board.is_game_over():
                        game_state = "GAME_OVER"
                    elif board.turn != player:
                        start_bot_turn()
                    else:
                        game_state = "PLAYER_TURN"
                        eval_pending = True
                        if move_queue:
                            # Opponent moves in a planned line are predictions only.
                            if move_queue.pop(0) != move_to_push:
                                move_queue.clear()
                                toast("Соперник ответил иначе. Очередь сброшена")
                            elif move_queue:
                                nxt = move_queue.pop(0)
                                if nxt in board.legal_moves:
                                    anim_piece, anim_start, anim_end, current_move_san, current_is_capture = setup_animation(
                                        board, nxt, flip_board)
                                    current_move = nxt
                                    anim_pos = anim_start
                                    anim_progress = 0.0
                                    game_state = "QUEUE_ANIMATING"
                                else:
                                    move_queue.clear()

            elif game_state == "GAME_OVER":
                app_state = "POST_GAME"
                toast_until = 0
                post_game_result, post_game_pgn_result = game_result(board, player, timeout_side, resigned)
                won = post_game_pgn_result == ("1-0" if player else "0-1")
                draw = post_game_pgn_result == "1/2-1/2"
                post_game_color = TEXT_COLOR if draw else (lobby.MINT if won else ANN_BLUNDER)
                if selected_opponent.get("is_adaptive") and rated and not draw:
                    adaptive_elo = clamp_elo(adaptive_elo + (50 if won else -50))
                    for opp in opponents:
                        if opp.get("is_adaptive"):
                            opp.update(adaptive_stats(adaptive_elo))
                            opp.update(elo=adaptive_elo, name=f"Адаптивный ({adaptive_elo} ELO)")
                    persist({"adaptive_elo": adaptive_elo})

                clear_hint()
                eval_pending = False
                eval_gen += 1
                review_gen += 1
                review_result.update({"done": False, "score": None, "best_move": None,
                                      "index": -1, "gen": review_gen})
                cancel_analysis()
                analysis_state.update({"done": False, "progress": 0,
                                       "annotations": {}, "blunders": [], "evals": [],
                                       "accuracy": {"white": None, "black": None}})
                if not autoplay and board.move_stack:
                    begin_analysis()

            elif game_state == "PLAYER_TURN":
                if board.is_game_over():
                    game_state = "GAME_OVER"
                else:
                    if eval_pending and not autoplay and not queue_mode and not promotion_pending:
                        start_eval_request()
                    if (eval_result.get("done")
                            and eval_result.get("gen") == eval_gen
                            and eval_result.get("score") is not None):
                        eval_score = eval_result["score"]
                    if (hint_result.get("done")
                            and hint_result.get("gen") == hint_gen
                            and not hint_result.get("shown")):
                        hint_result["shown"] = True
                        hint_move = hint_result.get("move")
                        if hint_move is not None and hint_move in board.legal_moves:
                            hint_result["expires"] = pygame.time.get_ticks() + 5000
                            try:
                                toast(f"Подсказка: {board.san(hint_move)}", (120, 235, 140), 5.0)
                            except Exception:
                                pass
                            if hint_result.get("score") is not None:
                                eval_score = hint_result["score"]

        elif app_state == "REVIEW":
            if (review_result.get("gen") != review_gen
                    or review_result.get("index") != review_index):
                request_review()
            elif (not review_result.get("done")
                  and (review_thread is None or not review_thread.is_alive())):
                request_review()

        # ---- Rendering ----
        mouse_pos = pygame.mouse.get_pos()
        can_resize = WIDTH - MIN_SIDEBAR_W > MIN_BOARD_SIZE
        hover_divider = (app_state in ("PLAYING", "REVIEW", "POST_GAME")
                         and not sidebar_collapsed
                         and abs(mouse_pos[0] - SIDEBAR_X) <= 7)
        want_we = can_resize and (sidebar_dragging or hover_divider)
        if want_we != sidebar_cursor_we:
            try:
                pygame.mouse.set_cursor(
                    pygame.SYSTEM_CURSOR_SIZEWE if want_we else pygame.SYSTEM_CURSOR_ARROW)
            except Exception:
                pass
            sidebar_cursor_we = want_we
        active_msg = active_toast()

        if app_state == "MENU":
            if settings_open and settings_panel is not None:
                overlay = make_layer(WIDTH, HEIGHT)
                overlay.fill((0, 0, 0, 150))
                screen.blit(overlay, (0, 0))
                settings_panel.draw(screen, "Настройки")
            elif load_modal:
                draw_load_modal(screen, load_text, load_error, mouse_pos)

        elif app_state == "PLAYING":
            screen.fill(BG_COLOR)
            current_board = preview_board if queue_mode else board
            last_move = current_board.peek() if current_board.move_stack else None
            draw_board(
                screen, current_board, flip_board, selected_square, valid_moves,
                inspect_moves, anim_piece, anim_pos, drag_piece,
                drag_pos if dragging else None, drag_from_sq, last_move,
                white_time if time_limit and sidebar_collapsed else None,
                black_time if time_limit and sidebar_collapsed else None,
                brilliant_square=brilliant_square,
            )
            for start_sq, end_sq in saved_arrows:
                draw_arrow(screen, sq_xy(start_sq, flip_board), sq_xy(end_sq, flip_board))
            if (is_drawing_arrow and arrow_start_sq is not None
                    and arrow_end_sq is not None and arrow_start_sq != arrow_end_sq):
                draw_arrow(screen, sq_xy(arrow_start_sq, flip_board),
                           sq_xy(arrow_end_sq, flip_board))
            if (game_state == "PLAYER_TURN" and not autoplay
                    and hint_result.get("done") and hint_result.get("gen") == hint_gen
                    and hint_result.get("move") is not None
                    and pygame.time.get_ticks() < hint_result.get("expires", 0)
                    and hint_result["move"] in board.legal_moves):
                hm = hint_result["move"]
                draw_arrow(screen, sq_xy(hm.from_square, flip_board),
                           sq_xy(hm.to_square, flip_board), (120, 255, 140, 220))
            if promotion_pending:
                draw_promotion_menu(screen, player)

            if queue_mode:
                msg, msg_col = "РЕЖИМ ОЧЕРЕДИ: отпустите колесико для запуска", (120, 255, 150)
            elif active_msg:
                msg, msg_col = active_msg, toast_color
            elif brilliant_square is not None:
                msg, msg_col = "Блестящий ход!!", ANN_BRILLIANT
            else:
                msg, msg_col = advice_text, advice_color
            if not sidebar_collapsed:
                draw_play_sidebar(screen, selected_opponent, move_sans, eval_score,
                                  game_state, paused, autoplay, mouse_pos, msg, msg_col,
                                  player, (white_time, black_time) if time_limit else None,
                                  board.turn, board.ply() - len(move_sans))
            draw_panel_toggle(screen, sidebar_collapsed, mouse_pos)

        elif app_state == "POST_GAME":
            msg = active_msg or "Ctrl+S — сохранить PGN · C — копировать FEN"
            msg_col = toast_color if active_msg else (165, 165, 175)
            if sidebar_collapsed:
                screen.fill(BG_COLOR)
                last_move = board.peek() if board.move_stack else None
                draw_board(screen, board, flip_board, last_move=last_move, brilliant_square=brilliant_square)
                overlay = make_layer(BOARD_SIZE, HEIGHT)
                overlay.fill((0, 0, 0, 190))
                screen.blit(overlay, (BOARD_X, 0))
                head = get_font(22, True).render("Партия окончена", True, (185, 185, 195))
                screen.blit(head, (BOARD_X + BOARD_SIZE // 2 - head.get_width() // 2,
                                   240))
                res_font = fit_text(post_game_result, BOARD_SIZE - 120, 44, 18, bold=True)
                res_surf = res_font.render(post_game_result, True, post_game_color)
                screen.blit(res_surf, (BOARD_X + BOARD_SIZE // 2 - res_surf.get_width() // 2,
                                       290))
                post_game_buttons = []
                btn_w, btn_h = 360, 52
                bx = BOARD_X + (BOARD_SIZE - btn_w) // 2
                by = 400
                specs = [
                    ("review", "Разбор партии", GREEN_BTN, GREEN_BTN_HOVER),
                    ("mistakes", "Перейти к ошибкам", lobby.CARD, lobby.HOVER),
                    ("save_pgn", "Сохранить PGN", lobby.CARD, lobby.HOVER),
                    ("copy_fen", "Копировать FEN", lobby.CARD, lobby.HOVER),
                    ("rematch", "Сыграть ещё раз", lobby.CARD, lobby.HOVER),
                    ("menu", "В главное меню", lobby.CARD, lobby.HOVER),
                ]
                for action, label, base, hover in specs:
                    rect = pygame.Rect(bx, by, btn_w, btn_h)
                    if action == "mistakes":
                        if analysis_state.get("running"):
                            label = f"Анализ... {analysis_state.get('progress', 0)}%"
                            base, hover = (95, 55, 55), (95, 55, 55)
                        elif analysis_state.get("done") and not analysis_state.get("blunders"):
                            label = "Ошибок не найдено"
                    draw_button(screen, rect, label, base, hover, mouse_pos,
                                max_size=19, min_size=12)
                    post_game_buttons.append((action, rect))
                    by += btn_h + 12
            else:
                post_game_buttons = draw_post_game(
                    screen, board, flip_board, post_game_result, post_game_color,
                    analysis_state, mouse_pos, msg, msg_col, brilliant_square)
            draw_panel_toggle(screen, sidebar_collapsed, mouse_pos)

        elif app_state == "REVIEW":
            screen.fill(BG_COLOR)
            cache_key = (id(board), start_fen, review_index)
            if review_cache["key"] != cache_key:
                cached_board = position_at(board, review_index)
                review_cache["key"] = cache_key
                review_cache["board"] = cached_board
            review_board = review_cache["board"]
            last_move = review_board.peek() if review_board.move_stack else None
            draw_board(screen, review_board, flip_board, last_move=last_move)
            if (review_result.get("done") and review_result.get("best_move")
                    and review_result.get("index") == review_index
                    and review_result.get("gen") == review_gen):
                bm = review_result["best_move"]
                draw_arrow(screen, sq_xy(bm.from_square, flip_board),
                           sq_xy(bm.to_square, flip_board), (255, 235, 70, 210))
            msg = active_msg or "Клик по графику — перейти к позиции"
            msg_col = toast_color if active_msg else (165, 165, 175)
            if not sidebar_collapsed:
                draw_review_sidebar(
                    screen, review_board, move_sans, review_index, analysis_state,
                    review_result, bool(settings.get("show_annotations", True)),
                    mouse_pos, msg, msg_col,
                )
            draw_panel_toggle(screen, sidebar_collapsed, mouse_pos)

        if app_state == "PLAYING" and confirm:
            overlay = make_layer(WIDTH, HEIGHT)
            overlay.fill((4, 9, 14, 175))
            screen.blit(overlay, (0, 0))
            lobby.draw_confirmation(screen, confirm, mouse_pos)
        elif app_state == "PLAYING" and paused:
            draw_toast(screen, "Пауза  ·  P для продолжения", lobby.MINT, BOARD_X + BOARD_SIZE // 2, 410)
        elif active_msg and (app_state == "MENU" or sidebar_collapsed):
            draw_toast(screen, active_msg, toast_color, WIDTH // 2, 784)
        pygame.display.flip()
        if limit:
            delay = 1 / limit - (time.perf_counter() - frame_start)
            if delay > 0:
                time.sleep(delay)


def self_test():
    """Smoke-test a packaged copy without opening a window or changing settings."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    pygame.init()
    try:
        display = pygame.display.set_mode((1250, 900))
        settings = load_settings()
        draw_menu(display, [MITTENS], settings, 0, (0, 0))
        SettingsPanel(settings, (215, 30, 820, 840)).draw(display)
        board = chess.Board()
        with open_engine(find_engine_path(), timeout=8) as engine:
            for _ in range(2):
                reply = engine_move(engine, board, 8, 5, 0.1, 20)
                if reply.move not in board.legal_moves:
                    raise RuntimeError("Stockfish returned an illegal move")
                board.push(reply.move)
            engine.quit()
        draw_board(display, board, last_move=board.peek())
        parse_position_input(export_pgn_text(chess.STARTING_FEN, board.move_stack))
    finally:
        pygame.quit()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        main()
