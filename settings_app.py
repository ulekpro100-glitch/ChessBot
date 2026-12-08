import pygame
import json
import sys
import os

# Настройки по умолчанию
DEFAULT_SETTINGS = {
    "bot_draw_score": 0,          # Насколько бот (враг) избегает ничьих (0-100)
    "white_bot_draw_score": 50,   # Насколько автобот (G+J) избегает ничьих (0-100)
    "white_bot_time": 3.0         # Сколько секунд думает автобот за ход (0.5 - 10.0)
}

SETTINGS_FILE = "settings.json"

class Slider:
    def __init__(self, x, y, w, h, min_val, max_val, val, label, is_float=False):
        self.rect = pygame.Rect(x, y, w, h)
        self.min_val = min_val
        self.max_val = max_val
        self.val = val
        self.label = label
        self.is_float = is_float
        self.dragging = False
        self.handle_radius = 12
        self.calculate_handle_pos()

    def calculate_handle_pos(self):
        ratio = (self.val - self.min_val) / (self.max_val - self.min_val)
        self.handle_x = self.rect.x + ratio * self.rect.width
        self.handle_y = self.rect.centery

    def draw(self, screen, font):
        val_str = f"{self.val:.1f}" if self.is_float else f"{int(self.val)}"
        text = font.render(f"{self.label}: {val_str}", True, (255, 255, 255))
        screen.blit(text, (self.rect.x, self.rect.y - 35))

        # Линия фона
        pygame.draw.line(screen, (80, 80, 80), (self.rect.x, self.rect.centery), 
                         (self.rect.right, self.rect.centery), 6)
        
        # Активная часть линии
        pygame.draw.line(screen, (100, 200, 255), (self.rect.x, self.rect.centery), 
                         (self.handle_x, self.rect.centery), 6)

        # Кружок-ползунок
        color = (200, 200, 200) if self.dragging else (255, 255, 255)
        pygame.draw.circle(screen, color, (int(self.handle_x), self.handle_y), self.handle_radius)
        pygame.draw.circle(screen, (0, 0, 0), (int(self.handle_x), self.handle_y), self.handle_radius, 2)

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            dist = ((mx - self.handle_x)**2 + (my - self.handle_y)**2)**0.5
            if dist <= self.handle_radius + 10: # Чуть больше зона захвата
                self.dragging = True

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False

        elif event.type == pygame.MOUSEMOTION and self.dragging:
            mx = event.pos[0]
            mx = max(self.rect.x, min(mx, self.rect.right))
            
            ratio = (mx - self.rect.x) / self.rect.width
            self.val = self.min_val + ratio * (self.max_val - self.min_val)
            
            if not self.is_float:
                self.val = round(self.val)
                
            self.calculate_handle_pos()

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                data = json.load(f)
                return {**DEFAULT_SETTINGS, **data}
        except:
            pass
    return DEFAULT_SETTINGS.copy()

def main():
    pygame.init()
    # Увеличили высоту окна, чтобы всё влезло
    WIDTH, HEIGHT = 800, 550
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Chess PRO - Settings")
    clock = pygame.time.Clock()
    
    font = pygame.font.SysFont("Arial", 20, bold=True)
    font_btn = pygame.font.SysFont("Arial", 24, bold=True)

    settings = load_settings()

    # Раздвинули ползунки по высоте
    sliders = [
        Slider(200, 100, 400, 10, 0, 100, settings["bot_draw_score"], "Bot Draw Score (0=neutral, 100=avoid draw)", False),
        Slider(200, 230, 400, 10, 0, 100, settings["white_bot_draw_score"], "Auto-Bot Draw Score (G+J)", False),
        Slider(200, 360, 400, 10, 0.5, 10.0, settings["white_bot_time"], "Auto-Bot Time (seconds)", True)
    ]

    # Кнопка теперь в самом низу и имеет нормальный размер
    save_btn_rect = pygame.Rect(WIDTH//2 - 125, 460, 250, 60)

    running = True
    while running:
        mx, my = pygame.mouse.get_pos()
        
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
                
            for slider in sliders:
                slider.handle_event(event)

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if save_btn_rect.collidepoint(event.pos):
                    new_settings = {
                        "bot_draw_score": int(sliders[0].val),
                        "white_bot_draw_score": int(sliders[1].val),
                        "white_bot_time": round(sliders[2].val, 1)
                    }
                    with open(SETTINGS_FILE, "w") as f:
                        json.dump(new_settings, f, indent=4)
                    print("Settings saved to settings.json!")
                    running = False

        # --- Отрисовка ---
        screen.fill((35, 35, 40))
        
        title = font.render("BOT SETTINGS (Saved to settings.json)", True, (200, 200, 200))
        screen.blit(title, (WIDTH//2 - title.get_width()//2, 20))

        for slider in sliders:
            slider.draw(screen, font)

        # Кнопка сохранения
        btn_color = (100, 200, 100) if save_btn_rect.collidepoint(mx, my) else (60, 140, 60)
        pygame.draw.rect(screen, btn_color, save_btn_rect, border_radius=10)
        pygame.draw.rect(screen, (40, 100, 40), save_btn_rect, 2, border_radius=10) # Обводка
        
        btn_text = font_btn.render("Save & Close", True, (255, 255, 255))
        screen.blit(btn_text, (save_btn_rect.centerx - btn_text.get_width()//2, 
                               save_btn_rect.centery - btn_text.get_height()//2))

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()