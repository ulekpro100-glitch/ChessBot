"""Verify core logic for ChessBot. Run: python -m unittest -v test_bot.py"""
import os
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame

import bot
import settings_store
from settings_ui import SettingsPanel


class SettingsTests(unittest.TestCase):
    def test_save_merges_and_keeps_other_keys(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "settings.json")
            settings_store.save_settings({"adaptive_elo": 700}, path)
            merged = settings_store.save_settings({"flip_board": True}, path)
            self.assertEqual(merged["adaptive_elo"], 700)
            self.assertTrue(merged["flip_board"])
            loaded = settings_store.load_settings(path)
            self.assertEqual(loaded["adaptive_elo"], 700)
            self.assertIn("analysis_time", loaded)

    def test_opponents_created_from_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "opponents.json")
            opponents = settings_store.load_opponents(path)
            self.assertGreaterEqual(len(opponents), 11)
            self.assertTrue(any(o.get("is_adaptive") for o in opponents))
            self.assertTrue(os.path.exists(path))

    def test_settings_panel_returns_all_changed_keys(self):
        panel = SettingsPanel(settings_store.load_settings(), pygame.Rect(310, 30, 630, 840))
        values = panel.values()
        for key in settings_store.DEFAULT_SETTINGS:
            self.assertIn(key, values)


class PureLogicTests(unittest.TestCase):
    def test_format_helpers(self):
        self.assertEqual(bot.format_time(65), "01:05")
        self.assertEqual(bot.format_time(0), "00:00")
        self.assertEqual(bot.format_eval(120), "+1.20")
        self.assertEqual(bot.format_eval(-50), "-0.50")
        self.assertEqual(bot.format_eval(10000), "МАТ")

    def test_parse_fen_and_pgn_roundtrip(self):
        fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        board, start_fen, sans = bot.parse_position_input(fen)
        self.assertEqual(board.fen(), fen)
        self.assertEqual(start_fen, fen)
        self.assertEqual(sans, [])

        moves = [chess.Move.from_uci(u) for u in ("e2e4", "e7e5", "g1f3")]
        pgn = bot.export_pgn_text(chess.STARTING_FEN, moves, "1-0")
        board2, start2, sans2 = bot.parse_position_input(pgn)
        self.assertEqual(start2, chess.STARTING_FEN)
        self.assertEqual(sans2, ["e4", "e5", "Nf3"])
        self.assertEqual(len(board2.move_stack), 3)

        with self.assertRaises(ValueError):
            bot.parse_position_input("not a position")

    def test_compute_analysis_flags_blunder(self):
        evals = [0, -350, -350]
        turns = [chess.WHITE, chess.BLACK]
        annotations, blunders, accuracy = bot.compute_analysis(evals, turns)
        self.assertEqual(annotations[0], "??")
        self.assertIn(0, blunders)
        self.assertLess(accuracy["white"], 100)
        self.assertEqual(accuracy["black"], 100)

    def test_inspect_moves_for_opponent_piece(self):
        board = chess.Board()
        board.push_uci("e2e4")
        moves = bot.get_moves_for_square(board, chess.E7, force_side=True)
        self.assertEqual({m.uci() for m in moves}, {"e7e6", "e7e5"})

    def test_custom_opponent_uses_settings(self):
        opp = settings_store.custom_opponent({
            "custom_skill": 4, "custom_depth": 3,
            "custom_time": 0.2, "custom_blunder": 40,
        })
        self.assertEqual(opp["skill"], 4)
        self.assertEqual(opp["depth"], 3)
        self.assertAlmostEqual(opp["blunder"], 0.4)
        self.assertTrue(opp["is_custom"])


class BrilliantMoveTests(unittest.TestCase):
    def test_knight_sacrifice_with_check_is_brilliant(self):
        board = chess.Board("7k/6pp/8/4N3/8/8/8/4K3 w - - 0 1")
        self.assertTrue(bot.is_brilliant_move(board, chess.Move.from_uci("e5g6")))

    def test_quiet_pawn_move_is_not_brilliant(self):
        board = chess.Board()
        self.assertFalse(bot.is_brilliant_move(board, chess.Move.from_uci("e2e4")))

    def test_king_check_adjacent_is_not_brilliant(self):
        board = chess.Board("7k/8/8/8/8/8/5Q2/4K3 w - - 0 1")
        self.assertFalse(bot.is_brilliant_move(board, chess.Move.from_uci("f2f7")))

    def test_brilliant_badge_renders(self):
        pygame.init()
        screen = pygame.display.set_mode((bot.WIDTH, bot.HEIGHT))
        board = chess.Board("7k/6pp/8/4N3/8/8/8/4K3 w - - 0 1")
        move = chess.Move.from_uci("e5g6")
        board.push(move)
        bot.draw_board(screen, board, False, last_move=move,
                       brilliant_square=move.to_square)
        self.assertTrue(True)


class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((bot.WIDTH, bot.HEIGHT))

    def test_menu_buttons_inside_window_and_no_overlap(self):
        settings = settings_store.load_settings()
        opponents = settings_store.load_opponents()
        opp_buttons, time_buttons, actions = bot.draw_menu(
            self.screen, opponents, settings, 0, (0, 0))
        all_rects = [r for r, _ in opp_buttons] + [r for r, _ in time_buttons] + list(actions.values())
        for rect in all_rects:
            self.assertGreaterEqual(rect.x, 0)
            self.assertGreaterEqual(rect.y, 0)
            self.assertLessEqual(rect.right, bot.WIDTH)
            self.assertLessEqual(rect.bottom, bot.HEIGHT)
        for i in range(len(opp_buttons)):
            for j in range(i + 1, len(opp_buttons)):
                self.assertFalse(opp_buttons[i][0].colliderect(opp_buttons[j][0]))
        for time_rect, _ in time_buttons:
            for opp_rect, _ in opp_buttons:
                self.assertFalse(time_rect.colliderect(opp_rect))
            self.assertGreater(time_rect.y, max(r.bottom for r, _ in opp_buttons))

    def test_sidebar_resize_updates_layout_and_clamps(self):
        try:
            bot.set_layout(1600, 1.2)
            bot.set_board_size(700)
            self.assertEqual(bot.SIDEBAR_X, 700)
            self.assertEqual(bot.SIDEBAR_W, 900)
            self.assertEqual(bot.SQ_SIZE, 700 // 8)
            self.assertEqual(bot.sidebar_content_width(), 900 - 2 * bot.SIDEBAR_OX)
            bot.set_board_size(10)
            self.assertEqual(bot.BOARD_SIZE, bot.MIN_BOARD_SIZE)
            bot.set_board_size(1100)
            self.assertEqual(bot.BOARD_SIZE, bot.HEIGHT)
            self.assertEqual(bot.SIDEBAR_X, 1100)
            self.assertEqual(bot.SIDEBAR_W, 500)
            bot.set_board_size(9999)
            self.assertEqual(bot.BOARD_SIZE, bot.HEIGHT)
            self.assertEqual(bot.SIDEBAR_W, bot.MIN_SIDEBAR_W)
            bot.set_board_offset(True)
            self.assertEqual(bot.BOARD_X, (bot.WIDTH - bot.BOARD_SIZE) // 2)
            bot.set_board_offset(False)
            self.assertEqual(bot.BOARD_X, 0)
        finally:
            bot.set_layout(1250, 1.0)

    def test_scaled_fonts_keep_logical_sizes(self):
        import ui_widgets
        ui_widgets.set_ui_scale(1.0)
        font1 = ui_widgets.piece_font(84)
        size1 = font1.size("Q")
        surf1 = font1.render("Q", True, (0, 0, 0))
        ui_widgets.set_ui_scale(1.5)
        font2 = ui_widgets.piece_font(84)
        size2 = font2.size("Q")
        surf2 = font2.render("Q", True, (0, 0, 0))
        self.assertLessEqual(abs(size1[0] - size2[0]), 2)
        self.assertLessEqual(abs(size1[1] - size2[1]), 2)
        self.assertLessEqual(abs(surf1.get_width() - surf2.get_width()), 2)
        self.assertLessEqual(abs(surf1.get_height() - surf2.get_height()), 2)
        ui_widgets.set_ui_scale(1.0)

    def test_play_review_postgame_render_smoke(self):
        board = chess.Board()
        sans = []
        for uci in ("e2e4", "e7e5", "g1f3"):
            move = chess.Move.from_uci(uci)
            sans.append(board.san(move))
            board.push(move)
        self.screen.fill(bot.BG_COLOR)
        bot.draw_board(self.screen, board, False, last_move=board.peek(),
                       white_time=60, black_time=50)
        bot.draw_play_sidebar(self.screen, {"name": "Test", "elo": 100}, sans, 25,
                              "PLAYER_TURN", False, False, (0, 0), "test", (255, 255, 255))
        analysis = {"running": False, "done": True, "progress": 100,
                    "annotations": {0: "!", 1: "", 2: "??"}, "blunders": [2],
                    "evals": [0, 20, -10, -330], "accuracy": {"white": 80, "black": 95}}
        review = {"done": True, "score": -10, "best_move": pid_move(),
                  "index": 3, "gen": 1}
        bot.draw_review_sidebar(self.screen, board, sans, 3, analysis, review,
                                True, (0, 0), "msg", (255, 255, 255))
        bot.draw_post_game(self.screen, board, False, "Вы победили!", (100, 255, 100),
                           analysis, (0, 0), "msg", (255, 255, 255))
        panel = SettingsPanel(settings_store.load_settings(), pygame.Rect(310, 30, 630, 840))
        panel.draw(self.screen, "Настройки")
        self.assertTrue(True)


def pid_move():
    return chess.Move.from_uci("d2d4")


if __name__ == "__main__":
    unittest.main()
