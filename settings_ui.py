"""Settings panel shared by the in-game modal and settings_app.py."""
import pygame

from ui_widgets import Slider, draw_button, get_font

SLIDER_SPECS = {
    "bot_draw_score": ("Bot: избегать ничьих", 0, 100, False, None),
    "white_bot_draw_score": ("Авто-бот: избегать ничьих", 0, 100, False, None),
    "white_bot_time": ("Авто-бот: время (с)", 0.5, 10.0, True, "{:.1f} с"),
    "analysis_time": ("Анализ: время/ход (с)", 0.05, 1.0, True, "{:.2f} с"),
    "custom_blunder": ("Свой бот: зевки (%)", 0, 60, False, "{} %"),
    "custom_skill": ("Свой бот: Skill", 0, 20, False, None),
    "custom_depth": ("Свой бот: глубина", 1, 20, False, None),
    "custom_time": ("Свой бот: время (с)", 0.1, 5.0, True, "{:.1f} с"),
}

LEFT_KEYS = ["bot_draw_score", "white_bot_draw_score", "white_bot_time",
             "analysis_time", "custom_blunder"]
RIGHT_KEYS = ["custom_skill", "custom_depth", "custom_time"]

TOGGLE_SPECS = [
    ("sound_enabled", "Звук"),
    ("show_annotations", "Пометки ходов"),
    ("flip_board", "Переворот доски"),
]


class SettingsPanel:
    def __init__(self, settings, rect):
        self.rect = pygame.Rect(rect)
        self.settings = dict(settings)
        self.sliders = {}
        self.toggles = []

        inner_x = self.rect.x + 32
        inner_w = self.rect.width - 64
        gap = 28
        col_w = (inner_w - gap) // 2
        right_x = inner_x + col_w + gap

        base_y = self.rect.y + 105
        row_step = 103
        for i, key in enumerate(LEFT_KEYS):
            self.sliders[key] = self._make_slider(key, inner_x, base_y + i * row_step, col_w)
        for i, key in enumerate(RIGHT_KEYS):
            self.sliders[key] = self._make_slider(key, right_x, base_y + i * row_step, col_w)

        toggle_y = self.rect.bottom - 172
        toggle_h = 46
        toggle_gap = 12
        toggle_w = (inner_w - toggle_gap * (len(TOGGLE_SPECS) - 1)) // len(TOGGLE_SPECS)
        for i, (key, label) in enumerate(TOGGLE_SPECS):
            r = pygame.Rect(inner_x + i * (toggle_w + toggle_gap), toggle_y, toggle_w, toggle_h)
            self.toggles.append({"key": key, "label": label, "rect": r})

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
        result.update({key: (slider.val if slider.is_float else int(round(slider.val)))
                       for key, slider in self.sliders.items()})
        for toggle in self.toggles:
            result[toggle["key"]] = bool(self.settings.get(toggle["key"], True))
        return result

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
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

    def draw(self, surface, title="Настройки"):
        pygame.draw.rect(surface, (38, 38, 44), self.rect, border_radius=16)
        pygame.draw.rect(surface, (95, 95, 110), self.rect, 2, border_radius=16)

        font_title = get_font(34, True)
        t = font_title.render(title, True, (255, 255, 255))
        surface.blit(t, (self.rect.centerx - t.get_width() // 2, self.rect.y + 18))

        font_label = get_font(16, True)
        font_value = get_font(16, True)
        for slider in self.sliders.values():
            slider.draw(surface, font_label, font_value)

        mouse_pos = pygame.mouse.get_pos()
        for toggle in self.toggles:
            enabled = bool(self.settings.get(toggle["key"], True))
            draw_button(
                surface, toggle["rect"], f"{toggle['label']}: {'ВКЛ' if enabled else 'ВЫКЛ'}",
                (60, 140, 80) if enabled else (80, 80, 85),
                (80, 180, 100) if enabled else (110, 110, 115),
                mouse_pos, max_size=16, min_size=11, selected=enabled,
            )

        draw_button(surface, self.save_rect, "Сохранить", (55, 145, 75), (75, 185, 95),
                    mouse_pos, max_size=20, min_size=13)
        draw_button(surface, self.cancel_rect, "Отмена", (110, 70, 70), (150, 90, 90),
                    mouse_pos, max_size=20, min_size=13)
