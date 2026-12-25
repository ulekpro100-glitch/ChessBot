"""Chess pieces and opponent portraits cached at display resolution."""
from pathlib import Path
from functools import lru_cache
from io import BytesIO

import pygame
import ui_widgets

# Name, fur, secondary markings, accent, backdrop
STYLES = {
    "Sleepy Kitten": ("marmalade", "#ffb459", "#df7338", "#ffda8b", "#593f3e"),
    "Curious Puppy": ("dog", "#f6ca92", "#af6441", "#fcc29a", "#584135"),
    "Fluffy Paw": ("bunny", "#faf1ff", "#d0b8ed", "#f0acda", "#483c60"),
    "Angry Goose": ("goose", "#fff6da", "#ffb549", "#ffbd6c", "#4b4047"),
    "Street Cat": ("cat", "#7893ae", "#405369", "#94cbec", "#294555"),
    "Sly Fox": ("fox", "#ff914c", "#c95735", "#ffc587", "#603d36"),
    "Wise Owl": ("owl", "#ba93e6", "#745291", "#dab2ff", "#43385d"),
    "Wolf Pack": ("wolf", "#92b6d2", "#495e7d", "#9fddff", "#2b4662"),
    "Little Tiger": ("tiger", "#ffad43", "#663938", "#ffc368", "#523936"),
    "Bear Boss": ("bear", "#bf8056", "#774338", "#f5b88b", "#4b3337"),
    "Mittens": ("tabby", "#dda877", "#ba7648", "#ffda99", "#644844"),
    "adaptive": ("robot", "#c0adff", "#8067cc", "#c7a6ff", "#403959"),
    "custom": ("robot", "#7fe8cf", "#4b9e99", "#7ff6db", "#254448"),
}
INK = "#202035"
CREAM = "#fff2d6"


def identity(opponent):
    if opponent.get("is_adaptive"):
        return "adaptive"
    if opponent.get("is_custom"):
        return "custom"
    return opponent["name"] if opponent.get("name") in STYLES else "custom"


def path(d, fill, stroke="none", width=2):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>'


def oval(x, y, rx, ry, fill):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}"/>'


def mirror(element):
    return element + f'<g transform="translate(100 0) scale(-1 1)">{element}</g>'


def star(x, y, r, color):
    return path(f"M{x} {y-r}l{r*.25} {r*.75} {r*.75} {r*.25} {-r*.75} {r*.25} {-r*.25} {r*.75} {-r*.25} {-r*.75} {-r*.75} {-r*.25} {r*.75} {-r*.25}Z", color)


def portrait(key):
    kind, fur, dark, accent, backdrop = STYLES[key]
    if kind == "robot":
        return (oval(50, 16, 7, 7, accent) + path("M50 20V35", "none", dark, 5)
                + mirror(oval(14, 53, 8, 14, dark))
                + path("M15 49Q15 28 35 28H65Q85 28 85 49V63Q85 82 66 82H34Q15 82 15 63Z", fur)
                + path("M23 51Q23 39 36 39H64Q77 39 77 51V59Q77 72 64 72H36Q23 72 23 59Z", INK)
                + mirror(oval(37, 54, 4, 7, "#7afcda"))
                + path("M46 61Q50 65 54 61", "none", "#7afcda", 2))
    if kind == "goose":
        return (path("M30 90Q38 72 24 60Q8 23 48 16Q85 13 83 52Q82 68 70 72L78 90Z", fur)
                + path("M24 25L40 19L29 10Q50 9 55 21Z", fur)
                + mirror(oval(33, 47, 4, 6, INK) + path("M23 34L40 41", "none", INK, 4))
                + path("M31 62Q50 42 69 62Q71 72 50 73Q29 72 31 62Z", dark)
                + path("M32 63Q50 60 68 63", "none", "#b45035"))
    if kind == "owl":
        return (path("M13 18L33 27Q50 21 67 27L87 18L84 47Q99 85 50 92Q1 85 16 47Z", fur)
                + mirror(oval(32, 54, 20, 22, CREAM) + oval(33, 53, 13, 14, dark)
                         + oval(33, 53, 9, 10, INK) + oval(30, 49, 3, 3, "white"))
                + path("M43 66L50 61L57 66L50 76Z", "#ffac4f")
                + path("M19 30L45 40M81 30L55 40", "none", dark, 4))
    if kind in ("bear", "tiger"):
        ears = oval(23, 31, 16, 16, fur) + oval(23, 31, 10, 10, dark)
    elif kind == "bunny":
        ears = oval(32, 27, 11, 25, fur) + oval(32, 26, 6, 18, "#fcadc6")
    elif kind == "dog":
        ears = path("M39 29Q22 10 11 35Q0 68 19 67L36 53Z", dark)
    else:
        ears = (path("M13 49Q9 24 14 12Q18 7 39 29L33 48Z", fur)
                + path("M19 39L17 20L33 33Z", "#ef928b"))
    result = mirror(ears)
    if kind in ("fox", "wolf"):
        result += path("M7 63L18 41Q25 23 50 23Q75 23 82 41L93 63L50 91Z", fur)
        result += mirror(path("M9 62Q35 58 51 77L50 91Z", CREAM))
        result += path("M37 24L50 48L63 24Q50 19 37 24", dark)
    else:
        result += oval(50, 57, 37, 33, dark)
        result += oval(50, 54, 37, 32, fur)
    if kind in ("tiger", "marmalade", "cat"):
        result += path("M37 25L42 36L44 24L50 41L56 24L58 36L63 25Q50 20 37 25Z", dark)
        result += mirror(path("M14 48L25 52L13 56L24 62L15 63Z", dark))
    if kind == "dog":
        result += oval(33, 49, 14, 17, dark)
    if kind in ("bear", "dog", "bunny"):
        result += oval(50, 68, 20, 15, CREAM)
    else:
        result += mirror(oval(42, 68, 11, 9, CREAM))
    if kind == "marmalade":
        result += mirror(path("M26 52Q33 61 40 52", "none", INK, 3.2))
    else:
        result += mirror(oval(33, 52, 4.7, 6, INK) + oval(31.5, 50, 1.6, 1.6, "white"))
    if kind in ("wolf", "fox", "bear"):
        result += mirror(path("M25 40L40 45", "none", INK, 3))
    if kind in ("marmalade", "bunny", "dog"):
        result += mirror(oval(27, 63, 5, 2.7, "#f08d82"))
    if kind == "dog":
        result += oval(50, 75, 4, 6, "#e96774")
    result += path("M44 62Q50 59 56 62L50 68Z", INK)
    result += path("M50 66V69Q46 75 41 70M50 69Q54 75 59 70", "none", INK, 2.1)
    if kind in ("marmalade", "cat", "tiger"):
        result += mirror(path("M27 67L8 64M27 70L10 75", "none", INK, 1.7))
    return result


@lru_cache(maxsize=128)
def raster(body, w, h, pixel_w, pixel_h):
    source = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{pixel_w}" height="{pixel_h}" '
              f'viewBox="0 0 {w} {h}">{body}</svg>')
    return pygame.image.load(BytesIO(source.encode()), "art.svg")


def blit_svg(surface, body, rect, view=(100, 100)):
    x, y, width, height = rect
    scale = ui_widgets.FONT_SCALE
    pixels = round(width * scale), round(height * scale)
    surface.blit(raster(body, *view, *pixels), (x, y))


@lru_cache(maxsize=32)
def badge(key):
    bg = STYLES[key][-1]
    return oval(50, 50, 50, 50, bg) + ("" if key == "Mittens" else portrait(key))


@lru_cache(maxsize=32)
def landscape(key):
    _, _, _, accent, bg = STYLES[key]
    # Twilight sky with a checkerboard floor in perspective.
    result = (f'<defs><linearGradient id="sky" x1="0%" y1="0%" x2="0%" y2="100%">'
              f'<stop offset="0%" stop-color="#202b45"/><stop offset="100%" stop-color="{bg}"/>'
              '</linearGradient></defs><rect width="340" height="238" rx="18" fill="url(#sky)"/>')
    result += oval(170, 114, 94, 94, bg)
    result += f'<circle cx="170" cy="114" r="95" stroke="{accent}" stroke-opacity=".35" fill="none"/>'
    for x, y, radius in ((51, 74, 6), (81, 33, 3), (64, 121, 3), (283, 92, 4),
                         (267, 35, 7), (306, 58, 2), (303, 143, 5), (28, 101, 2)):
        result += star(x, y, radius, accent)
    result += path("M0 164L44 125L83 164L125 141L240 155L266 132L295 161L340 118V211H0Z", "#28354b")
    result += path("M0 149L74 184L126 153L206 174L260 160L292 175L340 145V215H0Z", "#19283b")
    result += path("M0 183H340V220Q340 238 322 238H18Q0 238 0 220Z", "#192336")
    for row, (top, bottom) in enumerate(((183, 194), (194, 211), (211, 238))):
        for col in range(-4, 4):
            if (row + col) % 2:
                x1 = 170 + col * (34 + row * 6)
                x2 = 170 + col * (40 + row * 6)
                result += path(f"M{x1} {top}h{34 + row*6}L{x2+40+row*6} {bottom}H{x2}Z", "#28354b")
    if key == "Mittens":
        return result
    result += oval(170, 194, 75, 10, "#101929")
    result += '<g transform="translate(72 15) scale(1.96)">' + portrait(key) + '</g>'
    return result


@lru_cache(maxsize=1)
def _tabby():
    # Clip the original portrait to the kitten's outline so the same sky
    # and chessboard remain visible behind every opponent.
    source = pygame.image.load(str(Path(__file__).with_name("assets") / "mittens.png"))
    cutout = pygame.Surface(source.get_size(), pygame.SRCALPHA)
    outline = [
        (50, 48), (52, 31), (56, 23), (61, 21), (71, 25), (86, 36),
        (108, 62), (120, 57), (132, 58), (134, 54), (139, 66), (139, 51),
        (155, 52), (155, 57), (161, 54), (164, 64), (168, 56), (169, 62),
        (173, 57), (184, 57), (195, 62), (215, 39), (234, 24), (244, 21),
        (249, 24), (253, 34), (254, 53), (251, 89), (246, 115), (249, 128),
        (247, 140), (241, 145), (246, 146), (241, 156), (239, 154),
        (239, 169), (233, 168), (237, 172), (232, 193), (226, 201),
        (205, 217), (218, 237), (213, 236), (224, 246), (220, 247),
        (228, 258), (232, 275), (233, 297), (231, 333), (69, 333),
        (66, 297), (67, 270), (73, 249), (79, 247), (76, 244), (83, 242),
        (80, 238), (98, 217), (78, 203), (71, 194), (63, 162), (68, 160),
        (62, 158), (59, 152), (63, 151), (56, 143), (62, 142), (54, 135),
        (55, 123), (58, 114), (53, 89),
    ]
    pygame.draw.polygon(cutout, "white", outline)
    cutout.blit(source, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return cutout


@lru_cache(maxsize=32)
def _tabby_portrait(width, height, large):
    key = "Mittens"
    view = (340, 238) if large else (100, 100)
    background = landscape(key) if large else badge(key)
    image = raster(background, *view, width, height).copy()
    if large:
        w = round(height * 304 / 334)
        kitten = pygame.transform.smoothscale(_tabby(), (w, height))
        image.blit(kitten, ((width - w) // 2, 0))
    else:
        face = _tabby().subsurface((18, 8, 268, 268))
        image.blit(pygame.transform.smoothscale(face, (width, height)), (0, 0))
        # Clip the chest to the curved bottom of the badge, leaving ears free.
        mask = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.ellipse(mask, "white", mask.get_rect())
        pygame.draw.rect(mask, "white", (0, 0, width, height // 2))
        image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return image


def draw_portrait(screen, key, rect, *, large=False):
    if key == "Mittens":
        w, h = (round(value * ui_widgets.FONT_SCALE) for value in rect[2:])
        screen.blit(_tabby_portrait(w, h, large), rect[:2])
    elif large:
        blit_svg(screen, landscape(key), rect, (340, 238))
    else:
        blit_svg(screen, badge(key), rect)


# Silhouettes share a baseline and outline so both sets read on every board.
@lru_cache(maxsize=12)
def chess_piece(symbol, white):
    edge = "#152134"
    body = "#fffdf2" if white else "#29384f"
    detail = edge if white else "#b1c9df"
    shade = "#d1d8d9" if white else "#18263c"
    art = '<g opacity=".20">' + oval(50, 88, 36 if symbol != "p" else 29, 5, "#102136") + '</g>'

    def main(d):
        return path(d, body, edge, 3.4)

    def stripe(d):
        return path(d, "none", detail, 2.6)

    if symbol == "p":
        return (art + main("M29 74Q40 59 40 48A15 15 0 1 1 60 48Q60 59 71 74Z")
                + path("M53 51H59L67 72H55Z", shade)
                + main("M24 86V81Q24 72 35 72H65Q76 72 76 81V86Z")
                + stripe("M38 50Q50 53 62 50"))
    if symbol == "n":
        art += main("M25 73Q25 60 45 45L33 48L23 57Q14 56 13 46L28 25L29 12L42 20L49 10L53 20Q81 26 78 73Z")
        art += stripe("M52 27Q67 37 63 65M20 46L23 44")
        art += oval(35, 32, 3.2, 3.2, detail)
    elif symbol == "r":
        art += main("M24 74L31 64V41L22 34V15H34V25H44V15H56V25H66V15H78V34L69 41V64L76 74Z")
        art += path("M57 42H67V63L72 72H58Z", shade)
        art += stripe("M30 40H70M31 63H69")
    elif symbol == "b":
        art += oval(50, 16, 7, 7, edge) + oval(50, 16, 4, 4, body)
        art += main("M25 74Q38 66 37 56C13 42 39 27 50 19C61 27 87 42 63 56Q62 66 75 74Z")
        art += stripe("M39 55Q50 51 61 55M39 61H61M60 29L47 43")
    elif symbol == "q":
        art += main("M26 73Q36 61 30 49L16 28L36 42L33 21L44 36L50 15L56 36L67 21L64 42L84 28L70 49Q64 61 74 73Z")
        for cx, cy in ((16, 28), (33, 21), (50, 15), (67, 21), (84, 28)):
            art += oval(cx, cy, 5.2, 5.2, edge) + oval(cx, cy, 2.5, 2.5, body)
        art += stripe("M32 51Q50 46 68 51M34 59Q50 55 66 59")
    else:
        art += path("M50 10V33M42 18H58", "none", edge, 6)
        art += main("M24 73Q36 64 28 54C6 32 30 23 43 34L50 26L57 34C70 23 94 32 72 54Q64 64 76 73Z")
        art += stripe("M31 54Q50 48 69 54M33 62Q50 56 67 62M43 35L50 48L57 35")
    art += main("M17 86V81Q17 72 28 72H72Q83 72 83 81V86Z")
    art += path("M19 81H81V84H19Z", shade)
    return art
