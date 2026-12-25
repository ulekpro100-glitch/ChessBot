"""Game setup and confirmation dialogs. Rectangles double as hit targets."""
import pygame

from artwork import blit_svg, draw_portrait, identity, path

from settings_store import custom_opponent
from ui_widgets import draw_button, draw_fitted_text, get_font, piece_font

BG = (14, 21, 30)
PANEL = (23, 33, 45)
CARD = (33, 46, 61)
EDGE = (50, 67, 83)
FOCUS = (35, 77, 78)
MINT = (104, 232, 192)
HOVER = (45, 62, 79)
WHITE = (239, 245, 248)
SUB = (166, 185, 202)
INK = (11, 40, 40)
PAGE = 12


def label(screen, text, x, y, size, color=WHITE, bold=False):
    screen.blit(get_font(size, bold).render(text, True, color), (x, y))


def tile(screen, rect, mouse, selected=False):
    hovered = rect.collidepoint(mouse)
    pygame.draw.rect(screen, FOCUS if selected else HOVER if hovered else CARD,
                     rect, border_radius=12)
    pygame.draw.rect(screen, MINT if selected else SUB if hovered else EDGE, rect,
                     2 if selected else 1, border_radius=12)


def opponent_name(opp):
    return "Адаптивный" if opp.get("is_adaptive") else opp["name"]


def rating(opp):
    if opp.get("is_custom"):
        return f'Сила {opp["skill"]}   ·   Глубина {opp["depth"]}   ·   {opp["time"]:g} с'
    return "Максимум" if opp["elo"] == 9999 else f'{opp["elo"]} Elo'


def draw_setup(screen, opponents, settings, time_idx, mouse, times, selected, player, page):
    screen.fill(BG)
    left = (screen.get_width() - 1152) // 2
    right = left + 412
    custom = custom_opponent(settings)
    current = opponents[selected] if selected < len(opponents) else custom
    actions, cards, controls = {}, [], []

    # Keep launch controls separate from the selectable opponent grid.
    logo = piece_font(43).render("♞", True, MINT)
    screen.blit(logo, (left, 49 - logo.get_height() // 2))
    label(screen, "ChessBot", left + 47, 24, 34, WHITE, True)
    tag = pygame.Rect(left + 59 + get_font(34, True).size("ChessBot")[0], 38, 48, 25)
    pygame.draw.rect(screen, FOCUS, tag, border_radius=6)
    draw_fitted_text(screen, "PRO", tag, MINT, 14)
    actions["settings"] = pygame.Rect(left + 981, 27, 171, 45)
    tile(screen, actions["settings"], mouse)
    knobs = path("M4 6H20M4 12H20M4 18H20M9 4V8M15 10V14M8 16V20", "none", "#b3c6d9", 2)
    blit_svg(screen, knobs, (left + 1001, 38, 23, 23), (24, 24))
    label(screen, "Настройки", left + 1033, 37, 17, WHITE, True)
    pygame.draw.line(screen, EDGE, (left, 88), (left + 1152, 88))

    panel = pygame.Rect(left, 112, 372, 710)
    pygame.draw.rect(screen, PANEL, panel, border_radius=23)
    pygame.draw.rect(screen, EDGE, panel, 1, border_radius=23)
    if identity(current) == "Mittens":
        draw_portrait(screen, "Mittens", (left + 54, 127, 264, 290), large=True)
        draw_fitted_text(screen, opponent_name(current), (left + 54, 422, 174, 50),
                         WHITE, 28, align="left")
        rank = pygame.Rect(left + 238, 432, 80, 31)
        pygame.draw.rect(screen, FOCUS, rank, border_radius=10)
        draw_fitted_text(screen, rating(current), rank, MINT, 17)
    else:
        draw_portrait(screen, identity(current), (left + 16, 128, 340, 238), large=True)
        draw_fitted_text(screen, opponent_name(current), (left + 12, 380, 348, 44), WHITE, 30)
        draw_fitted_text(screen, rating(current), (left + 12, 430, 348, 28), MINT, 18)
    pygame.draw.line(screen, EDGE, (left + 25, 478), (left + 347, 478))
    label(screen, "Ваш цвет", left + 25, 495, 18, SUB, True)
    for i, (key, text) in enumerate((("white", "Белые"), ("black", "Чёрные"))):
        rect = pygame.Rect(left + 25 + i * 166, 532, 156, 53)
        actions[key] = rect
        tile(screen, rect, mouse, player == (i == 0))
        pygame.draw.circle(screen, WHITE, (rect.x + 29, rect.centery), 10)
        if i:
            pygame.draw.circle(screen, BG, (rect.x + 29, rect.centery), 9)
        draw_fitted_text(screen, text, rect.move(12, 0), WHITE, 18)

    label(screen, "Время", left + 25, 600, 16, SUB, True)
    draw_fitted_text(screen, times[time_idx]["name"], (left + 126, 594, 229, 35),
                     WHITE, 17, align="right")
    actions["start"] = pygame.Rect(left + 25, 646, 322, 65)
    draw_button(screen, actions["start"], "Начать партию", MINT, (146, 247, 215), mouse,
                text_color=INK, max_size=23)
    actions["load"] = pygame.Rect(left + 25, 725, 322, 55)
    draw_button(screen, actions["load"], "Загрузить PGN / FEN", CARD, HOVER, mouse, max_size=17)
    label(screen, "Соперник", right, 108, 27, WHITE, True)
    pages = (len(opponents) + PAGE - 1) // PAGE
    if pages > 1:
        for i, (key, text) in enumerate((("prev", "<"), ("next", ">"))):
            rect = pygame.Rect(right + 635 + i * 56, 100, 46, 40)
            actions[key] = rect
            draw_button(screen, rect, text, CARD, HOVER, mouse)
        label(screen, f"{page + 1} / {pages}", right + 560, 110, 16, SUB)
    for i, opp in enumerate(opponents[page * PAGE:(page + 1) * PAGE]):
        row, col = divmod(i, 3)
        rect = pygame.Rect(right + col * 250, 159 + row * 95, 240, 83)
        cards.append((rect, opp))
        active = selected == page * PAGE + i
        tile(screen, rect, mouse, active)
        draw_portrait(screen, identity(opp), (rect.x + 12, rect.y + 13, 56, 56))
        color = MINT if active else (204, 174, 255) if opp.get("is_adaptive") else SUB
        draw_fitted_text(screen, opponent_name(opp), (rect.x + 71, rect.y + 12, 158, 30),
                         WHITE, 18, align="left")
        label(screen, rating(opp), rect.x + 80, rect.y + 44, 16, color, True)
        if active:
            point = (rect.right - 19, rect.bottom - 19)
            pygame.draw.circle(screen, MINT, point, 9)
            x, y = point
            pygame.draw.lines(screen, INK, False, [(x-4, y), (x-1, y+3), (x+4, y-3)], 2)

    rect = pygame.Rect(right, 539, 740, 59)
    tile(screen, rect, mouse, selected == len(opponents))
    draw_portrait(screen, "custom", (right + 21, 549, 39, 39))
    label(screen, "Свой уровень", right + 80, 556, 18, WHITE, True)
    draw_fitted_text(screen, rating(custom), (right + 207, 539, 521, 59), SUB, 16, align="right")
    cards.append((rect, custom))

    label(screen, "Контроль времени", right, 633, 27, WHITE, True)
    draw_fitted_text(screen, "Минуты + секунды за ход", (right + 340, 637, 405, 33),
                     SUB, 16, bold=False, align="right")
    for i, option in enumerate(times):
        row, col = divmod(i, 3)
        rect = pygame.Rect(right + col * 250, 689 + row * 72, 240, 60)
        tile(screen, rect, mouse, i == time_idx)
        draw_fitted_text(screen, option["name"], rect, MINT if i == time_idx else WHITE, 19)
        controls.append((rect, i))
    for x, key, text in ((left, "Enter", "Начать партию"), (left + 229, "F11", "Полный экран")):
        rect = pygame.Rect(x, 851, 53, 26)
        pygame.draw.rect(screen, EDGE, rect, 1, border_radius=6)
        draw_fitted_text(screen, key, rect, SUB, 14)
        label(screen, text, x + 64, 852, 15, SUB, True)
    return cards, controls, actions


def dialog_rects(width):
    x = width // 2
    return (pygame.Rect(x - 222, 475, 215, 54), pygame.Rect(x + 7, 475, 215, 54))


def draw_confirmation(screen, kind, mouse):
    x = screen.get_width() // 2
    pygame.draw.rect(screen, PANEL, (x - 250, 337, 500, 220), border_radius=18)
    resign = kind == "resign"
    title = "Сдаться?" if resign else "Вернуться в меню?"
    detail = "Вам будет засчитано поражение" if resign else "Несохранённые ходы будут потеряны"
    draw_fitted_text(screen, title, (x - 235, 364, 470, 40), WHITE, 28)
    draw_fitted_text(screen, detail, (x - 235, 414, 470, 32), SUB, 17, bold=False)
    cancel, accept = dialog_rects(screen.get_width())
    draw_button(screen, cancel, "Продолжить", CARD, HOVER, mouse)
    draw_button(screen, accept, "Сдаться" if resign else "В меню",
                (151, 59, 73), (180, 77, 83), mouse)
