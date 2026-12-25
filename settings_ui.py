"""Settings panel shared by the in-game modal and settings_app.py."""
import pygame

from ui_widgets import Slider, draw_button, get_font

BOARD_THEMES = {
    "jade": ("Нефрит", (230, 233, 213), (101, 146, 137)),
    "oak": ("Орех", (245, 224, 192), (179, 129, 94)),
    "ocean": ("Океан", (218, 232, 241), (112, 145, 180)),
}

SLIDER_SPECS = {
    "bot_draw_score": ("Избегать ничьих", 0, 100, False, None),
    "white_bot_draw_score": ("Автоигра · ничьи", 0, 100, False, None),
    "white_bot_time": ("Автоигра · время на ход", 0.5, 10.0, True, "{:.1f} с"),
    "analysis_time": ("Разбор · время на ход", 0.05, 1.0, True, "{:.2f} с"),
    "custom_blunder": ("Свой бот: зевки (%)", 0, 60, False, "{} %"),
    "custom_skill": ("Свой бот · сила", 0, 20, False, None),
    "custom_depth": ("Свой бот: глубина", 1, 20, False, None),
    "custom_time": ("Свой бот: время (с)", 0.1, 5.0, True, "{:.1f} с"),
}

LEFT_KEYS = ["bot_draw_score", "white_bot_draw_score", "white_bot_time",
             "analysis_time"]
RIGHT_KEYS = ["custom_skill", "custom_depth", "custom_time", "custom_blunder"]

TOGGLE_SPECS = [
    ("sound_enabled", "Звук"),
    ("show_annotations", "Пометки ходов"),
    ("flip_board", "Переворот доски"),
]


def monitor_hz():
    try:
        hz = pygame.display.get_current_refresh_rate()
        return hz if hz > 0 else 60
    except (AttributeError, pygame.error):
        return 60


class SettingsPanel:
    def __init__(self, settings, rect):
        self.rect = pygame.Rect(rect)
        self.settings = dict(settings)
        self.initial = dict(settings)
        self.sliders = {}
        self.toggles = []

        inner_x = self.rect.x + 32
        inner_w = self.rect.width - 64
        gap = 28
        col_w = (inner_w - gap) // 2
        right_x = inner_x + col_w + gap

        base_y = self.rect.y + 132
        row_step = 93
        for i, key in enumerate(LEFT_KEYS):
            self.sliders[key] = self._make_slider(key, inner_x, base_y + i * row_step, col_w)
        for i, key in enumerate(RIGHT_KEYS):
            self.sliders[key] = self._make_slider(key, right_x, base_y + i * row_step, col_w)

        toggle_y = self.rect.bottom - 236
        toggle_h = 46
        toggle_gap = 12
        toggle_w = (inner_w - toggle_gap * (len(TOGGLE_SPECS) - 1)) // len(TOGGLE_SPECS)
        for i, (key, label) in enumerate(TOGGLE_SPECS):
            r = pygame.Rect(inner_x + i * (toggle_w + toggle_gap), toggle_y, toggle_w, toggle_h)
            self.toggles.append({"key": key, "label": label, "rect": r})

        self.themes = {key: pygame.Rect(item["rect"].x, self.rect.bottom - 318,
                                        toggle_w, 60)
                       for key, item in zip(BOARD_THEMES, self.toggles)}
        self.settings.setdefault("vsync", False)
        self.manual_fps = settings.get("fps_limit", 0)
        self.fps_text = str(monitor_hz() if self.settings["vsync"] else self.manual_fps)
        self.focused = self.replace = False
        self.sync_rect = pygame.Rect(inner_x, toggle_y + 64, toggle_w, 46)
        self.fps_rect = pygame.Rect(self.rect.right - 134, toggle_y + 64, 102, 46)

        btn_w = 190
        btn_h = 54
        btn_y = self.rect.bottom - 92
        self.save_rect = pygame.Rect(self.rect.centerx - btn_w - 12, btn_y, btn_w, btn_h)
        self.cancel_rect = pygame.Rect(self.rect.centerx + 12, btn_y, btn_w, btn_h)

    def _make_slider(self, key, x, y, w):
        label, min_v, max_v, is_float, fmt = SLIDER_SPECS[key]
        value = self.settings.get(key, min_v)
        try:
            value = max(min_v, min(max_v, value))
        except Exception:
            value = min_v
        return Slider(x, y, w, min_v, max_v, value, label, is_float, key=key, fmt=fmt)

    def close_to(self, rect):
        """Return True if panel should be treated as closeable by click at rect."""
        return self.save_rect.colliderect(rect) or self.cancel_rect.colliderect(rect)

    def values(self):
        result = dict(self.settings)
        # The monitor rate is a live readout, not a second software limiter.
        result["fps_limit"] = self.manual_fps if result["vsync"] else int(self.fps_text or "0")
        result.update({key: (slider.val if slider.is_float else int(round(slider.val)))
                       for key, slider in self.sliders.items()})
        for toggle in self.toggles:
            result[toggle["key"]] = bool(self.settings.get(toggle["key"], True))
        return result

    def changes(self):
        return {k: v for k, v in self.values().items() if v != self.initial.get(k)}

    def handle_event(self, event):
        if self.focused and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                self.focused = False
            elif event.key == pygame.K_a and event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
                self.replace = True
            elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                self.settings["vsync"] = False
                self.fps_text = "" if self.replace or event.key == pygame.K_DELETE else self.fps_text[:-1]
                self.replace = False
            elif event.unicode and event.unicode in "0123456789":
                self.settings["vsync"] = False
                value = "" if self.replace or self.fps_text == "0" else self.fps_text
                self.fps_text = (value + event.unicode)[:3]
                self.replace = False
            return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.replace = self.fps_rect.collidepoint(event.pos)
            if self.sync_rect.collidepoint(event.pos):
                if self.settings["vsync"]:
                    self.fps_text = str(self.manual_fps)
                else:
                    self.manual_fps = int(self.fps_text or "0")
                    self.fps_text = str(monitor_hz())
                self.settings["vsync"] = not self.settings["vsync"]
                return None
            for key, rect in self.themes.items():
                if rect.collidepoint(event.pos):
                    self.settings["board_theme"] = key
                    return None
            for toggle in self.toggles:
                if toggle["rect"].collidepoint(event.pos):
                    key = toggle["key"]
                    self.settings[key] = not bool(self.settings.get(key, True))
                    return None
            if self.save_rect.collidepoint(event.pos):
                return "save"
            if self.cancel_rect.collidepoint(event.pos):
                return "cancel"
        for slider in self.sliders.values():
            slider.handle_event(event)
        return None

    def draw(self, surface, title="Настройки", mouse_pos=None):
        pygame.draw.rect(surface, (23, 33, 45), self.rect, border_radius=16)
        pygame.draw.rect(surface, (57, 78, 98), self.rect, 2, border_radius=16)

        font_title = get_font(34, True)
        t = font_title.render(title, True, (255, 255, 255))
        surface.blit(t, (self.rect.centerx - t.get_width() // 2, self.rect.y + 18))

        font_label = get_font(16, True)
        font_value = get_font(16, True)
        for slider in self.sliders.values():
            slider.draw(surface, font_label, font_value)

        if mouse_pos is None:
            mouse_pos = pygame.mouse.get_pos()
        heading = get_font(18, True).render("Цвет доски", True, (205, 221, 235))
        surface.blit(heading, (self.rect.x + 32, self.rect.bottom - 357))
        for key, rect in self.themes.items():
            name, light, dark = BOARD_THEMES[key]
            active = self.settings.get("board_theme", "jade") == key
            draw_button(surface, rect, name, (31, 69, 70) if active else (33, 46, 61),
                        (45, 80, 90), mouse_pos, max_size=17, selected=active)
            for i in range(4):
                square = pygame.Rect(rect.x + 14 + (i % 2) * 13, rect.centery - 13 + (i // 2) * 13, 13, 13)
                pygame.draw.rect(surface, light if i in (0, 3) else dark, square)
        for toggle in self.toggles:
            enabled = bool(self.settings.get(toggle["key"], True))
            draw_button(
                surface, toggle["rect"], f"{toggle['label']}: {'ВКЛ' if enabled else 'ВЫКЛ'}",
                (30, 104, 94) if enabled else (33, 46, 61),
                (36, 124, 112) if enabled else (45, 62, 79),
                mouse_pos, max_size=16, min_size=11, selected=enabled,
            )

        sync = self.settings["vsync"]
        draw_button(surface, self.sync_rect, "V-Sync  ·  " + ("ВКЛ" if sync else "ВЫКЛ"),
                    (30, 104, 94) if sync else (33, 46, 61), (45, 80, 90),
                    mouse_pos, max_size=17, selected=sync)
        label = "Лимит FPS    ·    по частоте экрана" if sync else "Лимит FPS    ·    0 — без ограничения"
        surface.blit(font_label.render(label, True, (205, 221, 235)),
                     (self.sync_rect.right + 24, self.fps_rect.y + 12))
        r = self.fps_rect
        pygame.draw.rect(surface, (13, 24, 35), r, border_radius=10)
        pygame.draw.rect(surface, (104, 232, 192) if self.focused else (80, 105, 127),
                         r, 2, border_radius=10)
        text = self.fps_text or (" " if self.focused else "0")
        if self.focused and not self.replace:
            text += "|"
        if self.focused and self.replace:
            pygame.draw.rect(surface, (30, 104, 94), r.inflate(-20, -12), border_radius=6)
        value = get_font(20, True).render(text, True, (239, 245, 248))
        surface.blit(value, value.get_rect(center=r.center))

        draw_button(surface, self.save_rect, "Сохранить", (25, 117, 99), (34, 138, 113),
                    mouse_pos, max_size=20, min_size=13)
        draw_button(surface, self.cancel_rect, "Отмена", (48, 65, 81), (63, 84, 105),
                    mouse_pos, max_size=20, min_size=13)
