import pygame
import chess
import chess.engine
import os
import sys
import threading
import math
import random
import json

# --- Window settings ---
GAME_SIZE = 900
REVIEW_WIDTH = 1250
HEIGHT = 900
BOARD_SIZE = 900
SQ_SIZE = BOARD_SIZE // 8
WIDTH = GAME_SIZE
FPS = 60

# Colors
WHITE_SQ = (240, 217, 181)
BLACK_SQ = (181, 136, 99)
HIGHLIGHT = (186, 202, 68)
TEXT_COLOR = (255, 255, 255)
BG_COLOR = (30, 30, 30)
SIDEBAR_COLOR = (40, 40, 45)
BTN_COLOR = (70, 70, 70)
BTN_HOVER = (100, 100, 100)
BTN_TEXT = (255, 255, 255)
AUTO_COLOR = (255, 100, 50)
RED_BTN = (180, 60, 60)
RED_BTN_HOVER = (220, 80, 80)
GREEN_BTN = (60, 150, 60)
GREEN_BTN_HOVER = (80, 200, 80)
BLUE_BTN = (60, 100, 180)
BLUE_BTN_HOVER = (80, 130, 220)
LASER_COLOR = (255, 50, 50)
LASER_GLOW = (255, 200, 200)

# Filled pieces (Unicode)
PIECES = {
    'p': '♟', 'n': '♞', 'b': '♝', 'r': '♜', 'q': '♛', 'k': '♚'
}

# --- OPPONENT LIST (Только ники на англ) ---
OPPONENTS = [
    {"elo": 100, "name": "Sleepy Kitten", "blunder": 0.80, "skill": 0, "depth": 1, "time": 0.01},
    {"elo": 200, "name": "Curious Puppy", "blunder": 0.70, "skill": 0, "depth": 1, "time": 0.05},
    {"elo": 300, "name": "Fluffy Paw", "blunder": 0.60, "skill": 0, "depth": 1, "time": 0.1},
    {"elo": 400, "name": "Angry Goose", "blunder": 0.50, "skill": 0, "depth": 2, "time": 0.1},
    {"elo": 500, "name": "Street Cat", "blunder": 0.40, "skill": 1, "depth": 2, "time": 0.15},
    {"elo": 600, "name": "Sly Fox", "blunder": 0.30, "skill": 2, "depth": 3, "time": 0.15},
    {"elo": 700, "name": "Wise Owl", "blunder": 0.20, "skill": 3, "depth": 4, "time": 0.2},
    {"elo": 800, "name": "Wolf Pack", "blunder": 0.15, "skill": 4, "depth": 5, "time": 0.2},
    {"elo": 900, "name": "Little Tiger", "blunder": 0.10, "skill": 5, "depth": 5, "time": 0.25},
    {"elo": 1000, "name": "Bear Boss", "blunder": 0.05, "skill": 6, "depth": 6, "time": 0.3},
    {"elo": 9999, "name": "Mittens", "blunder": 0.00, "skill": 20, "depth": 20, "time": 2.0}
]

def load_game_settings():
    try:
        with open("settings.json", "r") as f:
            return json.load(f)
    except:
        return {"bot_draw_score": 0, "white_bot_draw_score": 50, "white_bot_time": 3.0}

# --- ПОТОКОБЕЗОПАСНОСТЬ ---
bot_result = {'done': False, 'move': None, 'score': None, 'gen': 0}
white_bot_result = {'done': False, 'move': None, 'gen': 0}
review_result = {'done': False, 'score': None, 'best_move': None, 'index': -1}
game_analysis = {'running': False, 'progress': 0, 'done': False, 'blunders': []}
engine_lock = threading.Lock()

def draw_text_with_outline(surface, text, font, x, y, color, outline_color=(0, 0, 0)):
    outline_surf = font.render(text, True, outline_color)
    for dx in [-2, 0, 2]:
        for dy in [-2, 0, 2]:
            if dx != 0 or dy != 0:
                surface.blit(outline_surf, (x + dx, y + dy))
    text_surf = font.render(text, True, color)
    surface.blit(text_surf, (x, y))

def draw_arrow(screen, start_pos, end_pos, color=(255, 255, 0, 180)):
    dx = end_pos[0] - start_pos[0]
    dy = end_pos[1] - start_pos[1]
    length = math.hypot(dx, dy)
    if length < 10: return 

    angle = math.atan2(dy, dx)
    arrow_size = 25
    line_end_x = end_pos[0] - math.cos(angle) * (arrow_size - 5)
    line_end_y = end_pos[1] - math.sin(angle) * (arrow_size - 5)

    arrow_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    pygame.draw.line(arrow_surf, color, start_pos, (line_end_x, line_end_y), 12)
    
    left_x = end_pos[0] - math.cos(angle - math.pi/6) * arrow_size
    left_y = end_pos[1] - math.sin(angle - math.pi/6) * arrow_size
    right_x = end_pos[0] - math.cos(angle + math.pi/6) * arrow_size
    right_y = end_pos[1] - math.sin(angle + math.pi/6) * arrow_size
    
    pygame.draw.polygon(arrow_surf, color, [end_pos, (left_x, left_y), (right_x, right_y)])
    screen.blit(arrow_surf, (0, 0))

def get_moves_for_square(board, square):
    piece = board.piece_at(square)
    if not piece: return []
    fen_parts = board.fen().split()
    fen_parts[1] = 'w' if piece.color == chess.WHITE else 'b'
    temp_board = chess.Board(' '.join(fen_parts))
    return [m for m in temp_board.legal_moves if m.from_square == square]

def get_promotion_buttons():
    btn_w, btn_h = 100, 100
    gap = 20
    total_w = 4 * btn_w + 3 * gap
    start_x = (BOARD_SIZE - total_w) // 2
    start_y = (BOARD_SIZE - btn_h) // 2
    buttons = []
    for i, pt in enumerate([chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]):
        rect = pygame.Rect(start_x + i * (btn_w + gap), start_y, btn_w, btn_h)
        buttons.append((rect, pt))
    return buttons

def draw_board(screen, board, selected_square=None, valid_moves=None, inspect_moves=None, 
               anim_piece=None, anim_pos=None, 
               drag_piece=None, drag_pos=None, drag_from_sq=None,
               last_move=None):
    
    font_coord = pygame.font.SysFont("Arial", 16, bold=True)
    font_piece = pygame.font.SysFont("Segoe UI Symbol", 80)
    
    if valid_moves is None: valid_moves = []
    if inspect_moves is None: inspect_moves = []

    for row in range(8):
        for col in range(8):
            is_white_sq = (row + col) % 2 == 0
            color = WHITE_SQ if is_white_sq else BLACK_SQ
            
            if last_move and chess.square(col, 7 - row) in [last_move.from_square, last_move.to_square]:
                color = (205, 210, 100) if is_white_sq else (150, 160, 50)

            rect = pygame.Rect(col * SQ_SIZE, row * SQ_SIZE, SQ_SIZE, SQ_SIZE)
            pygame.draw.rect(screen, color, rect)
            
            if selected_square is not None and chess.square(col, 7 - row) == selected_square:
                pygame.draw.rect(screen, HIGHLIGHT, rect, 5)
                
            coord_color = BLACK_SQ if is_white_sq else WHITE_SQ
            if row == 7:
                letter = "abcdefgh"[col]
                text_surf = font_coord.render(letter, True, coord_color)
                screen.blit(text_surf, (rect.x + SQ_SIZE - 15, rect.y + SQ_SIZE - 20))
            if col == 0:
                number = str(8 - row)
                text_surf = font_coord.render(number, True, coord_color)
                screen.blit(text_surf, (rect.x + 5, rect.y + 5))

    for move in valid_moves:
        to_sq = move.to_square
        col = chess.square_file(to_sq)
        row = 7 - chess.square_rank(to_sq)
        s = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
        if board.piece_at(to_sq): pygame.draw.circle(s, (255, 0, 0, 180), (SQ_SIZE//2, SQ_SIZE//2), SQ_SIZE//2 - 4, 6)
        else: pygame.draw.circle(s, (50, 50, 50, 100), (SQ_SIZE//2, SQ_SIZE//2), SQ_SIZE//6)
        screen.blit(s, (col * SQ_SIZE, row * SQ_SIZE))

    for move in inspect_moves:
        to_sq = move.to_square
        col = chess.square_file(to_sq)
        row = 7 - chess.square_rank(to_sq)
        s = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
        if board.piece_at(to_sq): pygame.draw.circle(s, (0, 150, 255, 180), (SQ_SIZE//2, SQ_SIZE//2), SQ_SIZE//2 - 4, 6)
        else: pygame.draw.circle(s, (0, 150, 255, 150), (SQ_SIZE//2, SQ_SIZE//2), SQ_SIZE//6)
        screen.blit(s, (col * SQ_SIZE, row * SQ_SIZE))

    for square in chess.SQUARES:
        piece = board.piece_at(square)
        if piece:
            if anim_piece and square == anim_piece[1]: continue
            if drag_piece is not None and square == drag_from_sq: continue
            piece_str = PIECES[piece.symbol().lower()]
            col = chess.square_file(square)
            row = 7 - chess.square_rank(square)
            x = col * SQ_SIZE + (SQ_SIZE - font_piece.size(piece_str)[0]) // 2
            y = row * SQ_SIZE + (SQ_SIZE - font_piece.size(piece_str)[1]) // 2
            
            if piece.color == chess.WHITE: draw_text_with_outline(screen, piece_str, font_piece, x, y, (255, 255, 255))
            else: screen.blit(font_piece.render(piece_str, True, (0, 0, 0)), (x, y))

    if anim_piece and anim_pos:
        piece, _ = anim_piece
        piece_str = PIECES[piece.symbol().lower()]
        x = anim_pos[0] - font_piece.size(piece_str)[0] // 2
        y = anim_pos[1] - font_piece.size(piece_str)[1] // 2
        if piece.color == chess.WHITE: draw_text_with_outline(screen, piece_str, font_piece, x, y, (255, 255, 255))
        else: screen.blit(font_piece.render(piece_str, True, (0, 0, 0)), (x, y))

    if drag_piece is not None and drag_pos is not None:
        piece_str = PIECES[drag_piece.symbol().lower()]
        x = drag_pos[0] - font_piece.size(piece_str)[0] // 2
        y = drag_pos[1] - font_piece.size(piece_str)[1] // 2
        if drag_piece.color == chess.WHITE: draw_text_with_outline(screen, piece_str, font_piece, x, y, (255, 255, 255))
        else: screen.blit(font_piece.render(piece_str, True, (0, 0, 0)), (x, y))

def draw_promotion_menu(screen):
    overlay = pygame.Surface((BOARD_SIZE, HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 150))
    screen.blit(overlay, (0, 0))
    font_title = pygame.font.SysFont("Arial", 40, bold=True)
    title = font_title.render("Выберите фигуру (Esc - отмена)", True, (255, 255, 255))
    screen.blit(title, (BOARD_SIZE // 2 - title.get_width() // 2, HEIGHT // 2 - 150))
    
    buttons = get_promotion_buttons()
    mouse_pos = pygame.mouse.get_pos()
    font_piece = pygame.font.SysFont("Segoe UI Symbol", 80)
    piece_symbols = {chess.QUEEN: '♛', chess.ROOK: '♜', chess.BISHOP: '♝', chess.KNIGHT: '♞'}
    
    for rect, pt in buttons:
        color = (220, 220, 220) if rect.collidepoint(mouse_pos) else (180, 180, 180)
        pygame.draw.rect(screen, color, rect, border_radius=10)
        pygame.draw.rect(screen, (0, 0, 0), rect, 3, border_radius=10)
        sym = piece_symbols[pt]
        text = font_piece.render(sym, True, (0, 0, 0))
        screen.blit(text, (rect.x + rect.width//2 - text.get_width()//2, rect.y + rect.height//2 - text.get_height()//2))

def draw_sidebar(screen, board, review_index, font_ui, font_big, blunders=None):
    pygame.draw.rect(screen, SIDEBAR_COLOR, (BOARD_SIZE, 0, REVIEW_WIDTH - BOARD_SIZE, HEIGHT))
    pygame.draw.line(screen, (100, 100, 100), (BOARD_SIZE, 0), (BOARD_SIZE, HEIGHT), 2)

    title = font_big.render("Разбор партии", True, (255, 255, 255))
    screen.blit(title, (BOARD_SIZE + 20, 20))
    
    instructions = font_ui.render("← / → навигация | R - назад", True, (200, 200, 200))
    screen.blit(instructions, (BOARD_SIZE + 20, 60))

    move_list = list(board.move_stack)
    start_y = 100
    line_height = 30
    visible_moves = 20
    start_idx = max(0, review_index - visible_moves // 2)
    end_idx = min(len(move_list), start_idx + visible_moves)

    if blunders is None: blunders = []

    for i in range(start_idx, end_idx):
        move = move_list[i]
        move_num = (i // 2) + 1
        is_white = (i % 2 == 0)
        
        temp_b = chess.Board()
        for m in move_list[:i]: temp_b.push(m)
        san = temp_b.san(move)
        
        is_blunder = i in blunders
        text_color = (255, 100, 100) if is_blunder else ((255, 255, 100) if i == review_index - 1 else (200, 200, 200))
        prefix = "?? " if is_blunder else ""
        
        if is_white:
            screen.blit(font_ui.render(f"{move_num}.", True, (150, 150, 150)), (BOARD_SIZE + 20, start_y + (i - start_idx) * line_height))
            screen.blit(font_ui.render(f"{prefix}{san}", True, text_color), (BOARD_SIZE + 60, start_y + (i - start_idx) * line_height))
        else:
            screen.blit(font_ui.render(f"{prefix}{san}", True, text_color), (BOARD_SIZE + 180, start_y + (i - start_idx) * line_height))

    if review_result['done'] and review_result['index'] == review_index:
        score = review_result['score']
        if score is not None:
            eval_str = f"+{score/100:.2f}" if score > 0 else f"{score/100:.2f}"
            eval_color = (100, 255, 100) if score > 0 else (255, 100, 100) if score < 0 else (255, 255, 255)
            if abs(score) > 9000: eval_str = "МАТ"
            eval_text = font_big.render(f"Оценка: {eval_str}", True, eval_color)
            screen.blit(eval_text, (BOARD_SIZE + 20, HEIGHT - 100))
            
        best_move = review_result['best_move']
        if best_move:
            try:
                temp_b = chess.Board()
                for m in move_list[:review_index]: temp_b.push(m)
                san = temp_b.san(best_move)
                screen.blit(font_ui.render(f"Лучший ход: {san}", True, (100, 200, 255)), (BOARD_SIZE + 20, HEIGHT - 60))
            except: pass

def draw_menu(screen, font_big, font_small):
    screen.fill(BG_COLOR)
    title = font_big.render("Выберите соперника", True, (255, 255, 255))
    screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 50))
    mouse_pos = pygame.mouse.get_pos()
    buttons = []
    cols = 3
    btn_w, btn_h = 250, 80
    start_x = (WIDTH - (cols * btn_w + (cols - 1) * 20)) // 2
    start_y = 150
    
    for i, opp in enumerate(OPPONENTS):
        row = i // cols
        col = i % cols
        x = start_x + col * (btn_w + 20)
        y = start_y + row * (btn_h + 20)
        rect = pygame.Rect(x, y, btn_w, btn_h)
        color = BTN_HOVER if rect.collidepoint(mouse_pos) else BTN_COLOR
        if opp["elo"] == 9999: color = (150, 0, 0) if not rect.collidepoint(mouse_pos) else (200, 0, 0)
        
        pygame.draw.rect(screen, color, rect, border_radius=10)
        text_elo = font_small.render(f"{opp['elo']} ELO", True, BTN_TEXT)
        text_name = font_small.render(opp["name"], True, BTN_TEXT)
        screen.blit(text_elo, (x + btn_w//2 - text_elo.get_width()//2, y + 10))
        screen.blit(text_name, (x + btn_w//2 - text_name.get_width()//2, y + 40))
        buttons.append((rect, opp))
    return buttons

def draw_post_game(screen, board, result_text, result_color, font_big, font_ui):
    screen.fill(BG_COLOR)
    overlay = pygame.Surface((BOARD_SIZE, HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 200))
    draw_board(screen, board)
    screen.blit(overlay, (0, 0))

    title_surf = font_big.render(result_text, True, result_color)
    screen.blit(title_surf, (BOARD_SIZE // 2 - title_surf.get_width() // 2, 150))

    mouse_pos = pygame.mouse.get_pos()
    buttons = []

    btn1 = pygame.Rect(BOARD_SIZE // 2 - 200, 300, 400, 60)
    c1 = BLUE_BTN_HOVER if btn1.collidepoint(mouse_pos) else BLUE_BTN
    pygame.draw.rect(screen, c1, btn1, border_radius=10)
    t1 = font_ui.render("Разбор партии", True, (255, 255, 255))
    screen.blit(t1, (btn1.centerx - t1.get_width()//2, btn1.centery - t1.get_height()//2))
    buttons.append(("review", btn1))

    btn2 = pygame.Rect(BOARD_SIZE // 2 - 200, 400, 400, 60)
    c2 = RED_BTN_HOVER if btn2.collidepoint(mouse_pos) else RED_BTN
    if game_analysis['running']:
        c2 = (100, 50, 50)
        t2 = font_ui.render(f"Анализ... {game_analysis['progress']}%", True, (200, 200, 200))
    else:
        t2 = font_ui.render("Посмотреть в чем ошибки", True, (255, 255, 255))
    pygame.draw.rect(screen, c2, btn2, border_radius=10)
    screen.blit(t2, (btn2.centerx - t2.get_width()//2, btn2.centery - t2.get_height()//2))
    buttons.append(("mistakes", btn2))

    btn3 = pygame.Rect(BOARD_SIZE // 2 - 200, 500, 400, 60)
    c3 = GREEN_BTN_HOVER if btn3.collidepoint(mouse_pos) else GREEN_BTN
    pygame.draw.rect(screen, c3, btn3, border_radius=10)
    t3 = font_ui.render("В главное меню", True, (255, 255, 255))
    screen.blit(t3, (btn3.centerx - t3.get_width()//2, btn3.centery - t3.get_height()//2))
    buttons.append(("menu", btn3))

    return buttons

def background_analyse_game(board_copy, engine):
    global game_analysis
    moves = list(board_copy.move_stack)
    if not moves:
        game_analysis['done'] = True
        return

    b = chess.Board()
    evals = []
    try:
        with engine_lock:
            info = engine.analyse(b, chess.engine.Limit(time=0.2))
            evals.append(info["score"].white().score(mate_score=10000))
    except: evals.append(0)

    for i, move in enumerate(moves):
        b.push(move)
        try:
            with engine_lock:
                info = engine.analyse(b, chess.engine.Limit(time=0.2))
                score = info["score"].white().score(mate_score=10000)
                if score is None: score = evals[-1]
                evals.append(score)
        except: evals.append(evals[-1])
        game_analysis['progress'] = int(((i + 1) / len(moves)) * 100)

    blunders = []
    for i in range(1, len(evals)):
        if i % 2 == 1:
            diff = evals[i-1] - evals[i]
            if diff > 150: blunders.append(i - 1)

    game_analysis['blunders'] = blunders
    game_analysis['running'] = False
    game_analysis['done'] = True

def background_think(board_copy, engine, opponent, my_gen):
    global bot_result
    local_score = None
    local_move = None
    try:
        with engine_lock:
            if bot_result['gen'] != my_gen: return
            info = engine.analyse(board_copy, chess.engine.Limit(time=0.1))
            local_score = info["score"].white().score(mate_score=10000)
    except Exception: local_score = None

    if not board_copy.is_game_over():
        try:
            if random.random() < opponent["blunder"]:
                local_move = random.choice(list(board_copy.legal_moves))
            else:
                with engine_lock:
                    if bot_result['gen'] != my_gen: return
                    s = load_game_settings()
                    try: engine.configure({"Skill Level": opponent["skill"], "Draw Score": s["bot_draw_score"]})
                    except: engine.configure({"Skill Level": opponent["skill"]})
                    limit = chess.engine.Limit(depth=opponent["depth"], time=opponent["time"])
                    local_move = engine.play(board_copy, limit).move
        except Exception: local_move = None

    if bot_result['gen'] == my_gen:
        bot_result['move'] = local_move
        bot_result['score'] = local_score
        bot_result['done'] = True

def background_think_white(board_copy, engine, my_gen):
    global white_bot_result
    local_move = None
    try:
        with engine_lock:
            if white_bot_result['gen'] != my_gen: return
            s = load_game_settings()
            try: engine.configure({"Skill Level": 20, "Draw Score": s["white_bot_draw_score"]}) 
            except: engine.configure({"Skill Level": 20})
            result = engine.play(board_copy, chess.engine.Limit(depth=22, time=s["white_bot_time"]))
            local_move = result.move
    except Exception: local_move = None
    if white_bot_result['gen'] == my_gen:
        white_bot_result['move'] = local_move
        white_bot_result['done'] = True

def background_review_analyse(board_copy, engine, index, my_gen):
    global review_result
    try:
        with engine_lock:
            if bot_result['gen'] != my_gen: return
            info = engine.analyse(board_copy, chess.engine.Limit(time=0.3))
            score = info["score"].white().score(mate_score=10000)
            best_move = info["pv"][0] if "pv" in info and info["pv"] else None
            if bot_result['gen'] == my_gen:
                review_result['score'] = score
                review_result['best_move'] = best_move
                review_result['index'] = index
                review_result['done'] = True
    except Exception: pass

# --- НОВАЯ ФУНКЦИЯ ДЛЯ ЛАЗЕРОВ (АДАПТИРОВАННАЯ) ---
def draw_laser_sequence(screen, board, elapsed, laser_pawns, king_pixel, explosions, laser_rect, font_big):
    overlay = pygame.Surface((BOARD_SIZE, HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    draw_board(screen, board)
    screen.blit(overlay, (0, 0))
    
    if elapsed < 2.0:
        # Фаза 1: Лазеры сносят пешек
        text = font_big.render("РЕЖИМ ЛАЗЕРОВ", True, LASER_COLOR)
        screen.blit(text, (BOARD_SIZE//2 - text.get_width()//2, 50))
        
        for i, sq in enumerate(laser_pawns):
            if elapsed > 0.2 + i * 0.1:
                px = chess.square_file(sq) * SQ_SIZE + SQ_SIZE // 2
                py = (7 - chess.square_rank(sq)) * SQ_SIZE + SQ_SIZE // 2
                
                # Лазер
                pygame.draw.line(screen, LASER_GLOW, (px, 0), (px, py), 10)
                pygame.draw.line(screen, LASER_COLOR, (px, 0), (px, py), 4)
                
                if not any(math.hypot(e[0]-px, e[1]-py) < 5 for e in explosions):
                    explosions.append([px, py, 40])

    elif elapsed < 5.0:
        # Фаза 2: Король уворачивается
        text = font_big.render("КОРОЛЬ В ПАНИКЕ", True, LASER_COLOR)
        screen.blit(text, (BOARD_SIZE//2 - text.get_width()//2, 50))
        
        # Телепортация короля
        if random.random() < 0.2:
            king_pixel[0] = random.randint(100, BOARD_SIZE - 100)
            king_pixel[1] = random.randint(100, BOARD_SIZE - 100)
            
        font_king = pygame.font.SysFont("Segoe UI Symbol", 80)
        king_surf = font_king.render('♚', True, (0, 0, 0))
        screen.blit(king_surf, (king_pixel[0] - 40, king_pixel[1] - 40))
        
        for _ in range(8):
            target_x = random.randint(50, BOARD_SIZE-50)
            target_y = random.randint(50, BOARD_SIZE-50)
            start_x = random.choice([0, BOARD_SIZE])
            pygame.draw.line(screen, LASER_GLOW, (start_x, random.randint(0, HEIGHT)), (target_x, target_y), 8)
            pygame.draw.line(screen, LASER_COLOR, (start_x, random.randint(0, HEIGHT)), (target_x, target_y), 3)

    elif elapsed < 8.0:
        # Фаза 3: Окружение
        text = font_big.render("СДАВАЙСЯ!", True, (100, 255, 100))
        screen.blit(text, (BOARD_SIZE//2 - text.get_width()//2, 50))
        
        laser_rect.width = max(60, laser_rect.width - 10)
        laser_rect.height = max(60, laser_rect.height - 10)
        laser_rect.center = (BOARD_SIZE//2, HEIGHT//2)
        
        pygame.draw.rect(screen, LASER_GLOW, laser_rect, 12)
        pygame.draw.rect(screen, LASER_COLOR, laser_rect, 4)
        
        # Король ровно в центре!
        font_king = pygame.font.SysFont("Segoe UI Symbol", 80)
        king_surf = font_king.render('♚', True, (255, 0, 0))
        screen.blit(king_surf, (laser_rect.centerx - 40, laser_rect.centery - 40))

    else:
        # КОНЕЦ
        text = font_big.render("ПОБЕДА!", True, (100, 255, 100))
        screen.blit(text, (BOARD_SIZE//2 - text.get_width()//2, 50))

    for exp in explosions:
        pygame.draw.circle(screen, (255, 100, 0), (int(exp[0]), int(exp[1])), int(exp[2]), int(exp[2]//2))
        exp[2] -= 1
    explosions[:] = [e for e in explosions if e[2] > 0]

def main():
    global WIDTH, bot_result, white_bot_result, review_result, game_analysis
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Шахматы PRO")
    clock = pygame.time.Clock()

    engine_path = "stockfish.exe"
    if not os.path.exists(engine_path):
        print("Ошибка: stockfish.exe не найден!")
        return
    engine = chess.engine.SimpleEngine.popen_uci(engine_path)

    app_state = "MENU"
    selected_opponent = None
    board = chess.Board()
    history = []
    
    selected_square = None
    valid_moves = []
    inspect_square = None
    inspect_moves = []
    game_state = "PLAYER_TURN"
    
    dragging = False
    drag_piece = None
    drag_from_sq = None
    drag_pos = (0, 0)
    drag_start_pos = (0, 0)
    
    promotion_pending = False
    promotion_from_sq = None
    promotion_to_sq = None
    
    autoplay = False
    g_pressed = False
    j_pressed = False
    gj_triggered = False
    resigned = False
    
    saved_arrows = [] 
    is_drawing_arrow = False
    arrow_start_sq = None
    arrow_end_sq = None

    anim_piece = None
    anim_start, anim_end, anim_pos = (0, 0), (0, 0), (0, 0)
    anim_progress = 0.0
    current_move = None

    review_index = 0
    review_thread = None
    analysis_thread = None

    post_game_result = ""
    post_game_color = (255, 255, 255)
    post_game_buttons = []
    
    # Переменные для лазеров
    laser_start_time = 0
    laser_pawns = []
    laser_king_pixel = [0, 0]
    laser_explosions = []
    laser_rect = pygame.Rect(0, 0, 0, 0)

    resign_btn = pygame.Rect(10, 10, 100, 35)

    font_big = pygame.font.SysFont("Arial", 40, bold=True)
    font_ui = pygame.font.SysFont("Arial", 20, bold=True)
    advice_text = "Сделайте ход, и я скажу, хорош ли он."
    advice_color = (255, 255, 255)

    while True:
        target_width = REVIEW_WIDTH if app_state == "REVIEW" else GAME_SIZE
        if WIDTH != target_width:
            WIDTH = target_width
            screen = pygame.display.set_mode((WIDTH, HEIGHT))

        menu_buttons = draw_menu(screen, font_big, font_ui) if app_state == "MENU" else []

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                with engine_lock: engine.quit()
                pygame.quit()
                sys.exit()
                
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE and promotion_pending:
                    promotion_pending = False
                    promotion_from_sq = None
                    promotion_to_sq = None
                    selected_square = None
                    valid_moves = []
                    dragging = False
                    drag_piece = None
                    drag_from_sq = None
                    continue

                if app_state == "REVIEW":
                    if event.key == pygame.K_r: app_state = "POST_GAME"
                    elif event.key == pygame.K_LEFT and review_index > 0:
                        review_index -= 1
                        review_result['done'] = False
                    elif event.key == pygame.K_RIGHT and review_index < len(board.move_stack):
                        review_index += 1
                        review_result['done'] = False
                    continue

                if app_state == "PLAYING":
                    if event.key == pygame.K_g: g_pressed = True
                    elif event.key == pygame.K_j: j_pressed = True
                        
                    if g_pressed and j_pressed and not gj_triggered:
                        gj_triggered = True
                        autoplay = not autoplay
                        if autoplay:
                            advice_text = "🔥 АВТО-ИГРА ВКЛ"
                            advice_color = AUTO_COLOR
                            selected_square = None
                            valid_moves = []
                            inspect_square = None
                            inspect_moves = []
                        else:
                            advice_text = "Авто-игра ВЫКЛ"
                            advice_color = (255, 255, 255)
                            white_bot_result['gen'] += 1
                            if game_state == "WHITE_BOT_THINKING": game_state = "PLAYER_TURN"

            elif event.type == pygame.KEYUP:
                if event.key == pygame.K_g: g_pressed = False; gj_triggered = False
                elif event.key == pygame.K_j: j_pressed = False; gj_triggered = False

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if app_state == "MENU":
                    if event.button == 1: 
                        for rect, opp in menu_buttons:
                            if rect.collidepoint(event.pos):
                                selected_opponent = opp
                                app_state = "PLAYING"
                                board = chess.Board()
                                history = []
                                game_state = "PLAYER_TURN"
                                advice_text = f"Игра против: {opp['name']} ({opp['elo']} ELO)"
                                advice_color = (255, 255, 255)
                                saved_arrows = []
                                selected_square = None
                                valid_moves = []
                                inspect_square = None
                                inspect_moves = []
                                current_move = None
                                is_drawing_arrow = False
                                dragging = False
                                drag_piece = None
                                promotion_pending = False
                                resigned = False
                                bot_result['gen'] += 1
                                white_bot_result['gen'] += 1
                                break

                elif app_state == "POST_GAME":
                    if event.button == 1:
                        for action, rect in post_game_buttons:
                            if rect.collidepoint(event.pos):
                                if action == "review":
                                    app_state = "REVIEW"
                                    review_index = len(board.move_stack)
                                    review_result['done'] = False
                                    game_analysis['blunders'] = []
                                elif action == "mistakes":
                                    app_state = "REVIEW"
                                    if game_analysis['done'] and game_analysis['blunders']:
                                        review_index = game_analysis['blunders'][0] + 1
                                        review_result['done'] = False
                                    else:
                                        review_index = len(board.move_stack)
                                        review_result['done'] = False
                                elif action == "menu":
                                    app_state = "MENU"
                                break
                                
                elif app_state == "PLAYING":
                    if event.button == 1 and resign_btn.collidepoint(event.pos) and not board.is_game_over() and not autoplay:
                        resigned = True
                        game_state = "GAME_OVER"
                        continue

                    if promotion_pending:
                        if event.button == 1:
                            for rect, piece_type in get_promotion_buttons():
                                if rect.collidepoint(event.pos):
                                    move = chess.Move(promotion_from_sq, promotion_to_sq, promotion=piece_type)
                                    if move in board.legal_moves:
                                        history.append(board.fen())
                                        board.push(move)
                                        promotion_pending = False
                                        selected_square = None
                                        valid_moves = []
                                        dragging = False
                                        drag_piece = None
                                        drag_from_sq = None
                                        
                                        if not board.is_game_over():
                                            game_state = "BOT_THINKING"
                                            bot_result['gen'] += 1
                                            my_gen = bot_result['gen']
                                            bot_result['done'] = False
                                            bot_thread = threading.Thread(target=background_think, args=(board.copy(), engine, selected_opponent, my_gen))
                                            bot_thread.daemon = True
                                            bot_thread.start()
                                        else: game_state = "GAME_OVER"
                                    break
                        continue
                    
                    x, y = event.pos
                    if event.button == 3:
                        if 0 <= y < BOARD_SIZE and 0 <= x < BOARD_SIZE:
                            col = x // SQ_SIZE
                            row = y // SQ_SIZE
                            arrow_start_sq = chess.square(col, 7 - row)
                            arrow_end_sq = arrow_start_sq
                            is_drawing_arrow = True
                        continue
                    
                    if event.button == 1:
                        if 0 <= y < BOARD_SIZE and 0 <= x < BOARD_SIZE:
                            col = x // SQ_SIZE
                            row = y // SQ_SIZE
                            square = chess.square(col, 7 - row)

                            if game_state == "PLAYER_TURN" and not autoplay:
                                saved_arrows = [] 
                                inspect_square = None
                                inspect_moves = []

                                if selected_square is None:
                                    if board.piece_at(square) and board.piece_at(square).color == chess.WHITE:
                                        selected_square = square
                                        valid_moves = get_moves_for_square(board, square)
                                        dragging = True
                                        drag_piece = board.piece_at(square)
                                        drag_from_sq = square
                                        drag_pos = (x, y)
                                        drag_start_pos = (x, y)
                                    elif board.piece_at(square) and board.piece_at(square).color == chess.BLACK:
                                        inspect_square = square
                                        inspect_moves = get_moves_for_square(board, square)
                                else:
                                    possible_moves = [m for m in valid_moves if m.to_square == square]
                                    if possible_moves:
                                        move = possible_moves[0]
                                        if board.piece_at(move.from_square).piece_type == chess.PAWN and chess.square_rank(square) == 7:
                                            promotion_pending = True
                                            promotion_from_sq = move.from_square
                                            promotion_to_sq = square
                                            dragging = False
                                        else:
                                            history.append(board.fen())
                                            current_move = move
                                            anim_piece = (board.piece_at(move.from_square), move.from_square)
                                            anim_start = (chess.square_file(move.from_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(move.from_square)) * SQ_SIZE + SQ_SIZE // 2)
                                            anim_end = (chess.square_file(move.to_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(move.to_square)) * SQ_SIZE + SQ_SIZE // 2)
                                            anim_pos = anim_start
                                            anim_progress = 0.0
                                            game_state = "ANIMATING_PLAYER"
                                            selected_square = None
                                            valid_moves = []
                                            dragging = False
                                    else:
                                        if board.piece_at(square) and board.piece_at(square).color == chess.WHITE:
                                            selected_square = square
                                            valid_moves = get_moves_for_square(board, square)
                                            dragging = True
                                            drag_piece = board.piece_at(square)
                                            drag_from_sq = square
                                            drag_pos = (x, y)
                                            drag_start_pos = (x, y)
                                        elif board.piece_at(square) and board.piece_at(square).color == chess.BLACK:
                                            selected_square = None
                                            valid_moves = []
                                            inspect_square = square
                                            inspect_moves = get_moves_for_square(board, square)
                                        else:
                                            selected_square = None
                                            valid_moves = []

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 3 and is_drawing_arrow:
                    is_drawing_arrow = False
                    if arrow_start_sq is not None and arrow_end_sq is not None and arrow_start_sq != arrow_end_sq:
                        saved_arrows.append((arrow_start_sq, arrow_end_sq))
                    arrow_start_sq = None
                    arrow_end_sq = None
                
                elif event.button == 1 and dragging:
                    dragging = False
                    dx = event.pos[0] - drag_start_pos[0]
                    dy = event.pos[1] - drag_start_pos[1]
                    
                    if math.hypot(dx, dy) < 10:
                        drag_piece = None
                        drag_from_sq = None
                    else:
                        x, y = event.pos
                        if 0 <= y < BOARD_SIZE and 0 <= x < BOARD_SIZE:
                            col = x // SQ_SIZE
                            row = y // SQ_SIZE
                            target_square = chess.square(col, 7 - row)
                            move = next((m for m in valid_moves if m.to_square == target_square), None)
                            
                            if move:
                                if board.piece_at(drag_from_sq).piece_type == chess.PAWN and chess.square_rank(target_square) == 7:
                                    promotion_pending = True
                                    promotion_from_sq = drag_from_sq
                                    promotion_to_sq = target_square
                                else:
                                    history.append(board.fen())
                                    current_move = move
                                    anim_piece = (drag_piece, drag_from_sq)
                                    anim_start = event.pos
                                    anim_end = (chess.square_file(target_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(target_square)) * SQ_SIZE + SQ_SIZE // 2)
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
                        drag_piece = None
                        drag_from_sq = None

            elif event.type == pygame.MOUSEMOTION:
                if is_drawing_arrow:
                    x, y = event.pos
                    col = max(0, min(7, x // SQ_SIZE))
                    row = max(0, min(7, y // SQ_SIZE))
                    arrow_end_sq = chess.square(col, 7 - row)
                if dragging:
                    drag_pos = event.pos

        # --- ЛОГИКА ---
        if app_state == "PLAYING":
            if autoplay and game_state == "PLAYER_TURN" and not board.is_game_over() and not promotion_pending:
                game_state = "WHITE_BOT_THINKING"
                white_bot_result['gen'] += 1
                my_white_gen = white_bot_result['gen']
                white_bot_result['done'] = False
                advice_text = "🤖 Автобот думает..."
                advice_color = AUTO_COLOR
                white_thread = threading.Thread(target=background_think_white, args=(board.copy(), engine, my_white_gen))
                white_thread.daemon = True
                white_thread.start()
            
            if game_state == "WHITE_BOT_THINKING":
                if white_bot_result['done']:
                    current_move = white_bot_result['move']
                    if current_move:
                        history.append(board.fen())
                        anim_piece = (board.piece_at(current_move.from_square), current_move.from_square)
                        anim_start = (chess.square_file(current_move.from_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(current_move.from_square)) * SQ_SIZE + SQ_SIZE // 2)
                        anim_end = (chess.square_file(current_move.to_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(current_move.to_square)) * SQ_SIZE + SQ_SIZE // 2)
                        anim_pos = anim_start
                        anim_progress = 0.0
                        game_state = "ANIMATING_PLAYER"
                    else: game_state = "GAME_OVER"
            
            elif game_state in ["ANIMATING_PLAYER", "ANIMATING_BOT"]:
                anim_progress += clock.get_time() / 300.0
                if anim_progress >= 1.0: anim_progress = 1.0
                anim_pos = (anim_start[0] + (anim_end[0] - anim_start[0]) * anim_progress,
                            anim_start[1] + (anim_end[1] - anim_start[1]) * anim_progress)
                
                if anim_progress >= 1.0:
                    board.push(current_move)
                    anim_piece = None
                    
                    if game_state == "ANIMATING_PLAYER":
                        if not board.is_game_over():
                            # --- ШАНС НА ЛАЗЕРЫ (1%) ---
                            if random.random() < 0.01 and not autoplay:
                                app_state = "LASER_EASTER_EGG"
                                laser_start_time = pygame.time.get_ticks()
                                # Берем ТОЛЬКО черные пешки с реальной доски
                                laser_pawns = [sq for sq in chess.SQUARES if board.piece_at(sq) and board.piece_at(sq).symbol() == 'p']
                                
                                # Берем реальную позицию черного короля
                                black_king_sq = board.king(chess.BLACK)
                                if black_king_sq is not None:
                                    laser_king_pixel = [chess.square_file(black_king_sq) * SQ_SIZE + SQ_SIZE//2, 
                                                        (7 - chess.square_rank(black_king_sq)) * SQ_SIZE + SQ_SIZE//2]
                                else:
                                    laser_king_pixel = [BOARD_SIZE//2, BOARD_SIZE//2]
                                    
                                laser_explosions = []
                                laser_rect = pygame.Rect(100, 100, BOARD_SIZE - 200, BOARD_SIZE - 200)
                                continue

                            game_state = "BOT_THINKING"
                            bot_result['gen'] += 1
                            my_gen = bot_result['gen']
                            bot_result['done'] = False
                            bot_thread = threading.Thread(target=background_think, args=(board.copy(), engine, selected_opponent, my_gen))
                            bot_thread.daemon = True
                            bot_thread.start()
                        else: game_state = "GAME_OVER"
                    else:
                        if not board.is_game_over(): game_state = "PLAYER_TURN"
                        else: game_state = "GAME_OVER"

            elif game_state == "BOT_THINKING":
                if bot_result['done']:
                    if bot_result['score'] is not None:
                        if bot_result['score'] < -150: advice_text, advice_color = "❌ Плохая позиция. Защищайтесь!", (255, 100, 100)
                        elif bot_result['score'] > 150: advice_text, advice_color = "✅ Отличная позиция! Вы побеждаете.", (100, 255, 100)
                        else: advice_text, advice_color = "⚖️ Равная игра.", (255, 255, 255)
                    
                    current_move = bot_result['move']
                    if current_move:
                        anim_piece = (board.piece_at(current_move.from_square), current_move.from_square)
                        anim_start = (chess.square_file(current_move.from_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(current_move.from_square)) * SQ_SIZE + SQ_SIZE // 2)
                        anim_end = (chess.square_file(current_move.to_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(current_move.to_square)) * SQ_SIZE + SQ_SIZE // 2)
                        anim_pos = anim_start
                        anim_progress = 0.0
                        game_state = "ANIMATING_BOT"
                    else: game_state = "GAME_OVER"

            elif game_state == "GAME_OVER":
                app_state = "POST_GAME"
                game_analysis['running'] = False
                game_analysis['done'] = False
                game_analysis['progress'] = 0
                game_analysis['blunders'] = []
                
                if resigned:
                    post_game_result = "Вы сдались!"
                    post_game_color = (255, 100, 100)
                elif board.is_checkmate():
                    if board.turn == chess.WHITE:
                        post_game_result = "Вы проиграли!"
                        post_game_color = (255, 100, 100)
                    else:
                        post_game_result = "Вы победили!"
                        post_game_color = (100, 255, 100)
                else:
                    post_game_result = "Ничья!"
                    post_game_color = (255, 255, 255)
                
                if not autoplay and not resigned and len(board.move_stack) > 4:
                    game_analysis['running'] = True
                    analysis_thread = threading.Thread(target=background_analyse_game, args=(board.copy(), engine))
                    analysis_thread.daemon = True
                    analysis_thread.start()
                else:
                    game_analysis['done'] = True

        # --- ЛОГИКА ЛАЗЕРОВ ---
        elif app_state == "LASER_EASTER_EGG":
            elapsed = (pygame.time.get_ticks() - laser_start_time) / 1000.0
            
            # Удаляем пешки с доски визуально по мере их уничтожения
            for i, sq in enumerate(laser_pawns):
                if elapsed > 0.2 + i * 0.1:
                    if board.piece_at(sq):
                        board.remove_piece_at(sq)
            
            if elapsed >= 8.0:
                app_state = "POST_GAME"
                post_game_result = "ЛАЗЕРНАЯ ПОБЕДА!"
                post_game_color = (255, 50, 50)
                game_analysis['done'] = True

        elif app_state == "REVIEW":
            if not review_result['done']:
                temp_board = chess.Board()
                for m in board.move_stack[:review_index]: temp_board.push(m)
                
                if review_thread is None or not review_thread.is_alive():
                    bot_result['gen'] += 1
                    my_gen = bot_result['gen']
                    review_result['done'] = False
                    review_thread = threading.Thread(target=background_review_analyse, args=(temp_board, engine, review_index, my_gen))
                    review_thread.daemon = True
                    review_thread.start()

        # --- ОТРИСОВКА ---
        if app_state == "PLAYING":
            screen.fill(BG_COLOR)
            last_move = board.peek() if board.move_stack else None
            draw_board(screen, board, selected_square, valid_moves, inspect_moves, 
                       anim_piece, anim_pos, drag_piece, drag_pos if dragging else None, drag_from_sq, last_move)
            
            def get_sq_pos(sq):
                return (chess.square_file(sq) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(sq)) * SQ_SIZE + SQ_SIZE // 2)

            for start_sq, end_sq in saved_arrows:
                draw_arrow(screen, get_sq_pos(start_sq), get_sq_pos(end_sq))
            if is_drawing_arrow and arrow_start_sq is not None and arrow_end_sq is not None and arrow_start_sq != arrow_end_sq:
                draw_arrow(screen, get_sq_pos(arrow_start_sq), get_sq_pos(arrow_end_sq))
            if promotion_pending: draw_promotion_menu(screen)
            
            if not board.is_game_over() and not autoplay:
                mouse_pos = pygame.mouse.get_pos()
                r_color = RED_BTN_HOVER if resign_btn.collidepoint(mouse_pos) else RED_BTN
                pygame.draw.rect(screen, r_color, resign_btn, border_radius=8)
                r_text = font_ui.render("Сдаться", True, (255, 255, 255))
                screen.blit(r_text, (resign_btn.centerx - r_text.get_width()//2, resign_btn.centery - r_text.get_height()//2))

            screen.blit(font_ui.render(advice_text, True, advice_color), (120, 15))

        elif app_state == "LASER_EASTER_EGG":
            elapsed = (pygame.time.get_ticks() - laser_start_time) / 1000.0
            draw_laser_sequence(screen, board, elapsed, laser_pawns, laser_king_pixel, laser_explosions, laser_rect, font_big)

        elif app_state == "POST_GAME":
            post_game_buttons = draw_post_game(screen, board, post_game_result, post_game_color, font_big, font_ui)

        elif app_state == "REVIEW":
            screen.fill(BG_COLOR)
            review_board = chess.Board()
            for m in board.move_stack[:review_index]: review_board.push(m)
            last_move = board.move_stack[review_index - 1] if review_index > 0 else None
            
            draw_board(screen, review_board, last_move=last_move)
            
            if review_result['done'] and review_result['best_move'] and review_result['index'] == review_index:
                bm = review_result['best_move']
                start_pos = (chess.square_file(bm.from_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(bm.from_square)) * SQ_SIZE + SQ_SIZE // 2)
                end_pos = (chess.square_file(bm.to_square) * SQ_SIZE + SQ_SIZE // 2, (7 - chess.square_rank(bm.to_square)) * SQ_SIZE + SQ_SIZE // 2)
                draw_arrow(screen, start_pos, end_pos, (255, 255, 0, 150))
                
            draw_sidebar(screen, board, review_index, font_ui, font_big, game_analysis['blunders'])

        pygame.display.flip()
        clock.tick(FPS)

if __name__ == "__main__":
    main()