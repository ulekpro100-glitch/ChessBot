"""Small pygame UI helpers shared by bot.py and settings_app.py."""
import pygame

_FONT_CACHE = {}
_DEFAULT_FONT = "segoeui,dejavusans,arial"
_PIECE_FONT = "segoeuisymbol,dejavusans,applesymbols"
FONT_SCALE = 1.0


class ScaledText:
    """Font render result whose sizes stay in logical (unscaled) coordinates."""
    __slots__ = ("raw", "_w", "_h")

    def __init__(self, raw, width, height):
        self.raw = raw
        self._w = width
        self._h = height

    def get_width(self):
        return self._w

    def get_height(self):
        return self._h

    def get_size(self):
        return (self._w, self._h)

    def get_rect(self, **kwargs):
        rect = pygame.Rect(0, 0, self._w, self._h)
        for key, value in kwargs.items():
            setattr(rect, key, value)
        return rect


class ScaledFont:
    """Wraps a native-resolution font while reporting logical sizes."""
    def __init__(self, font, scale):
        self.font = font
        self.scale = scale

    def size(self, text):
        w, h = self.font.size(text)
        return (round(w / self.scale), round(h / self.scale))

    def render(self, text, antialias, color, background=None):
        if background is None:
            raw = self.font.render(text, antialias, color)
        else:
            raw = self.font.render(text, antialias, color, background)
        return ScaledText(raw, round(raw.get_width() / self.scale),
                          round(raw.get_height() / self.scale))

    def get_height(self):
        return round(self.font.get_height() / self.scale)

    def get_linesize(self):
        return round(self.font.get_linesize() / self.scale)


def set_ui_scale(scale):
    global FONT_SCALE
    FONT_SCALE = float(scale) if scale and scale > 0 else 1.0
    _FONT_CACHE.clear()


def get_font(size, bold=False, name=_DEFAULT_FONT):
    scale = FONT_SCALE
    key = (name, int(size), bool(bold), scale)
    font = _FONT_CACHE.get(key)
    if font is None:
        pixel_size = max(1, int(round(int(size) * scale)))
        base = pygame.font.SysFont(name, pixel_size, bold=bold)
        font = base if scale == 1.0 else ScaledFont(base, scale)
        _FONT_CACHE[key] = font
    return font


def piece_font(size):
    return get_font(size, name=_PIECE_FONT)


def fit_text(text, max_width, max_size=20, min_size=10, bold=True, name=_DEFAULT_FONT):
    """Pick the largest font size that fits text into max_width."""
    size = int(max_size)
    while size > min_size:
        font = get_font(size, bold, name)
        if font.size(text)[0] <= max_width:
            return font
        size -= 1
    return get_font(min_size, bold, name)


def draw_fitted_text(surface, text, rect, color, max_size=20, min_size=10,
                     bold=True, name=_DEFAULT_FONT, align="center"):
    rect = pygame.Rect(rect)
    pad = 8
    font = fit_text(text, max(1, rect.width - 2 * pad), max_size, min_size, bold, name)
    if font.size(text)[0] > rect.width - 2 * pad:
        short = text[:max(1, rect.width)]
        while len(short) > 1 and font.size(short + "…")[0] > rect.width - 2 * pad:
            short = short[:-1]
        text = short + "…"
    surf = font.render(text, True, color)
    if align == "center":
        x = rect.centerx - surf.get_width() // 2
    elif align == "right":
        x = rect.right - pad - surf.get_width()
    else:
        x = rect.x + pad
    y = rect.centery - surf.get_height() // 2
    surface.blit(surf, (x, y))
    return font


def draw_button(surface, rect, text, base_color, hover_color, mouse_pos,
                text_color=(255, 255, 255), max_size=20, min_size=11,
                selected=False):
    rect = pygame.Rect(rect)
    hovered = rect.collidepoint(mouse_pos)
    color = hover_color if hovered else base_color
    pygame.draw.rect(surface, color, rect, border_radius=10)
    if selected:
        pygame.draw.rect(surface, (104, 232, 192), rect, 2, border_radius=10)
    else:
        pygame.draw.rect(surface, (56, 76, 91), rect, 1, border_radius=10)
    draw_fitted_text(surface, text, rect, text_color, max_size=max_size,
                     min_size=min_size, bold=True)


class Slider:
    def __init__(self, x, y, w, min_val, max_val, val, label, is_float=False,
                 key=None, fmt=None):
        self.rect = pygame.Rect(x, y, w, 10)
        self.min_val = min_val
        self.max_val = max_val
        self.val = float(val)
        self.label = label
        self.is_float = is_float
        self.key = key
        self.fmt = fmt
        self.dragging = False
        self.handle_radius = 10
        self.label_rect = pygame.Rect(x, y - 34, w, 28)
        self._update_handle()

    def _update_handle(self):
        span = self.max_val - self.min_val
        ratio = 0.0 if span == 0 else (self.val - self.min_val) / span
        ratio = max(0.0, min(1.0, ratio))
        self.handle_x = self.rect.x + ratio * self.rect.width
        self.handle_y = self.rect.centery

    def _apply_mouse(self, mx):
        mx = max(self.rect.x, min(mx, self.rect.right))
        ratio = (mx - self.rect.x) / self.rect.width
        val = self.min_val + ratio * (self.max_val - self.min_val)
        if not self.is_float:
            val = round(val)
        else:
            val = round(val, 2)
        self.val = max(self.min_val, min(self.max_val, val))
        self._update_handle()

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            on_handle = (mx - self.handle_x) ** 2 + (my - self.handle_y) ** 2 <= (self.handle_radius + 10) ** 2
            if on_handle or self.rect.inflate(0, 24).collidepoint(mx, my):
                self.dragging = True
                self._apply_mouse(mx)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self._apply_mouse(event.pos[0])

    def value_str(self):
        if self.fmt:
            return self.fmt.format(self.val if self.is_float else int(self.val))
        if self.is_float:
            return f"{self.val:.2f}" if self.max_val <= 2 else f"{self.val:.1f}"
        return f"{int(round(self.val))}"

    def draw(self, surface, font_label, font_value):
        text = font_label.render(self.label, True, (220, 220, 220))
        surface.blit(text, (self.label_rect.x, self.label_rect.y + 2))
        val = font_value.render(self.value_str(), True, (104, 232, 192))
        surface.blit(val, (self.label_rect.right - val.get_width(), self.label_rect.y + 1))

        pygame.draw.rect(surface, (70, 70, 75), self.rect, border_radius=5)
        fill = pygame.Rect(self.rect.x, self.rect.y, int(self.handle_x - self.rect.x), self.rect.height)
        if fill.width > 0:
            pygame.draw.rect(surface, (72, 196, 167), fill, border_radius=5)
        color = (255, 255, 255) if self.dragging else (210, 210, 210)
        pygame.draw.circle(surface, color, (int(self.handle_x), int(self.handle_y)), self.handle_radius)
        pygame.draw.circle(surface, (20, 20, 20), (int(self.handle_x), int(self.handle_y)), self.handle_radius, 2)
