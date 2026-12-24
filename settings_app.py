"""Standalone settings window. The same panel is available inside ChessBot."""
import sys

import pygame

from settings_store import load_settings, save_settings
from settings_ui import SettingsPanel

WIDTH, HEIGHT = 900, 920


def main():
    pygame.init()
    w, h = pygame.display.get_desktop_sizes()[0]
    scale = min(1.0, w / WIDTH, (h - 90) / HEIGHT)
    window = pygame.display.set_mode((round(WIDTH * scale), round(HEIGHT * scale)))
    screen = pygame.Surface((WIDTH, HEIGHT))
    error = ""
    pygame.display.set_caption("ChessBot - Настройки")
    clock = pygame.time.Clock()

    panel = SettingsPanel(load_settings(), pygame.Rect(40, 40, WIDTH - 80, HEIGHT - 80))
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            else:
                if hasattr(event, "pos"):
                    event.pos = tuple(round(v / scale) for v in event.pos)
                action = panel.handle_event(event)
                if action == "save":
                    try:
                        save_settings(panel.changes())
                        running = False
                    except (OSError, ValueError):
                        error = "Не удалось записать settings.json"
                elif action == "cancel":
                    running = False

        screen.fill((30, 30, 34))
        mouse = tuple(round(v / scale) for v in pygame.mouse.get_pos())
        panel.draw(screen, "Настройки ChessBot", mouse)
        if error:
            screen.blit(pygame.font.SysFont("arial", 18).render(error, True, (255, 150, 150)), (70, 740))
        pygame.transform.smoothscale(screen, window.get_size(), window)
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
