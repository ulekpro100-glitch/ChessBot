"""Standalone settings window. The same panel is available inside ChessBot."""
import sys

import pygame

from settings_store import load_settings, save_settings
from settings_ui import SettingsPanel

WIDTH, HEIGHT = 900, 920


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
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
                action = panel.handle_event(event)
                if action == "save":
                    save_settings(panel.values())
                    running = False
                elif action == "cancel":
                    running = False

        screen.fill((30, 30, 34))
        panel.draw(screen, "Настройки ChessBot")
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
