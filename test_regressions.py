"""Regression coverage for game state, storage, UCI and scaled rendering."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import chess.engine
import pygame
import bot
import game_rules as rules
import settings_store as storage


class RuleTests(unittest.TestCase):
    def test_bad_fen(self):
        for fen in ("8/8/8/8/8/8/8/8 w - - 0 1", "8/8/8/8/8/8/8/Kk6 w - - 0 1"):
            with self.assertRaises(ValueError):
                bot.parse_position_input(fen)

    def test_illegal_pgn_cannot_load_partial_game(self):
        with patch("chess.pgn.LOGGER.error"):
            with self.assertRaises(ValueError):
                bot.parse_position_input("1. e4 e5 2. Bh6 *")

    def test_review_position_preserves_initial_board(self):
        board, start, _ = bot.parse_position_input("1. e4 e5 2. Nf3 *")
        self.assertEqual(rules.position_at(board, 0).fen(), start)
        self.assertEqual(rules.position_at(board, 1).peek().uci(), "e2e4")
        self.assertEqual(len(board.move_stack), 3)

    def test_black_start(self):
        fen = "7k/8/8/8/8/8/4P3/4K3 b - - 0 23"
        pgn = bot.export_pgn_text(fen, [chess.Move.from_uci("h8g7")])
        board, start, sans = bot.parse_position_input(pgn)
        self.assertEqual((start, sans), (fen, ["Kg7"]))
        self.assertEqual(list(rules.move_rows(3, board.ply() - 1, 3, 10)),
                         [(23, -1, 0), (24, 1, 2)])

    def test_black_promotion(self):
        board = chess.Board("7k/8/8/8/8/8/p7/4K3 b - - 0 1")
        moves = bot.get_moves_for_square(board, chess.A2)
        self.assertEqual({m.promotion for m in moves}, {2, 3, 4, 5})

    def test_undo_respects_import_and_side(self):
        board = chess.Board()
        board.push_san("e4")
        self.assertEqual(rules.undo_count(board, False, 0), 0)
        board.push_san("e5")
        self.assertEqual(rules.undo_count(board, False, 1), 1)
        self.assertEqual(rules.undo_count(board, True, 1), 0)
        board.push_san("Nf3")
        self.assertEqual(rules.undo_count(board, False, 1), 2)

    def test_black_wins(self):
        board, _, _ = bot.parse_position_input("1. f3 e5 2. g4 Qh4# 0-1")
        self.assertEqual(rules.game_result(board, False), ("Победа · мат", "0-1"))
        self.assertEqual(rules.game_result(chess.Board(), False, resigned=True)[1], "1-0")

    def test_timeout_without_mating_material(self):
        board = chess.Board("7k/8/8/8/8/8/4P3/4K3 w - - 0 1")
        self.assertEqual(rules.game_result(board, True, True)[1], "1/2-1/2")
        self.assertEqual(rules.game_result(board, True, False)[1], "1-0")
        self.assertEqual(bot.format_time(0.01), "00:01")

    def test_repeat_filter_preserves_history(self):
        board, _, _ = bot.parse_position_input("1. Nf3 Nf6 2. Ng1 *")
        before = board.fen()
        self.assertNotIn(chess.Move.from_uci("f6g8"), rules.candidate_moves(board, 20))
        self.assertIsNone(rules.candidate_moves(board, 0))
        self.assertEqual(board.fen(), before)
        self.assertEqual(len(board.move_stack), 3)

    def test_engine_budget_and_root_moves(self):
        engine = Mock(options={"Skill Level": 0})
        rules.engine_move(engine, chess.Board(), 7, 12, 4, 10, 1)
        args, kwargs = engine.play.call_args
        self.assertAlmostEqual(args[1].time, .15)
        self.assertEqual(kwargs["options"], {"Skill Level": 7})
        self.assertEqual(len(kwargs["root_moves"]), 20)

    def test_mittens_rating_does_not_limit_stockfish(self):
        engine = Mock(options={"Skill Level": 0, "UCI_LimitStrength": False})
        engine.play.return_value = chess.engine.PlayResult(chess.Move.from_uci("e2e4"), None)
        opp = next(o for o in storage.DEFAULT_OPPONENTS if o["name"] == "Mittens")
        self.assertEqual(bot.lobby.rating(opp), "1 Elo")
        self.assertEqual(opp["blunder"], 0)
        with patch.dict(bot.bot_result, gen=123), patch.object(bot.random, "random", return_value=0):
            bot.background_think(chess.Board(), engine, opp, 123, storage.DEFAULT_SETTINGS)
            self.assertEqual(bot.bot_result["move"].uci(), "e2e4")
        args, kwargs = engine.play.call_args
        self.assertEqual(kwargs["options"], {"Skill Level": 20})
        self.assertEqual((args[1].depth, args[1].time), (100, 2.0))

    def test_analysis_failure_is_not_perfect_accuracy(self):
        engine = Mock(options={})
        engine.analyse.side_effect = chess.engine.EngineError("test")
        with patch.dict(bot.analysis_state, token=42, cancel=False, running=True), patch("builtins.print"):
            bot.background_analyse_game(chess.STARTING_FEN, [], engine, 42, .05)
            self.assertTrue(bot.analysis_state["error"])
            self.assertFalse(bot.analysis_state["done"])
            self.assertFalse(bot.analysis_state["running"])

    def test_windows_engine_has_no_console(self):
        with patch.object(bot.sys, "platform", "win32"), \
             patch.object(bot.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
             patch.object(chess.engine.SimpleEngine, "popen_uci") as launch:
            bot.open_engine("stockfish.exe")
            launch.assert_called_once_with("stockfish.exe", timeout=5, creationflags=0x08000000)

    def test_unix_engine_uses_standard_pipes(self):
        for platform in ("linux", "darwin"):
            with patch.object(bot.sys, "platform", platform), \
                 patch.object(chess.engine.SimpleEngine, "popen_uci") as launch:
                bot.open_engine("./stockfish", timeout=8)
                launch.assert_called_once_with("./stockfish", timeout=8)

    @unittest.skipUnless(os.environ.get("CHESSBOT_TEST_ENGINE"), "Set CHESSBOT_TEST_ENGINE=1 for UCI")
    def test_local_stockfish(self):
        board = chess.Board()
        with bot.open_engine(bot.find_engine_path()) as engine:
            for _ in range(4):
                result = rules.engine_move(engine, board, 8, 6, .1, 20)
                self.assertIn(result.move, board.legal_moves)
                board.push(result.move)
            with patch.dict(bot.analysis_state, token=7, cancel=False):
                bot.background_analyse_game(chess.STARTING_FEN, board.move_stack, engine, 7, .05)
                self.assertTrue(bot.analysis_state["done"])
                self.assertEqual(len(bot.analysis_state["evals"]), 5)
                for i, move in enumerate(bot.analysis_state["best_moves"]):
                    self.assertIn(move, rules.position_at(board, i).legal_moves)
            engine.quit()


class StorageTests(unittest.TestCase):
    @patch.object(pygame.display, "get_current_refresh_rate", return_value=165, create=True)
    def test_video_settings(self, refresh):
        panel = bot.SettingsPanel(storage.DEFAULT_SETTINGS, (0, 0, 820, 840))
        for rect in (panel.sync_rect, panel.fps_rect):
            panel.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
            self.assertTrue(panel.values()["vsync"])
            self.assertEqual(panel.fps_text, "165")
        for c in "144":
            panel.handle_event(pygame.event.Event(pygame.KEYDOWN, key=ord(c), unicode=c))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            storage.save_settings(panel.changes(), path)
            settings = storage.load_settings(path)
        self.assertFalse(settings["vsync"])
        self.assertEqual(settings["fps_limit"], 144)
        with patch.object(pygame.display, "is_vsync", return_value=False, create=True), \
             patch.object(pygame.display, "get_current_refresh_rate", return_value=75, create=True):
            self.assertEqual(bot.frame_limit(settings), 144)
            self.assertEqual(bot.frame_limit(dict(settings, vsync=False)), 144)
            self.assertEqual(bot.frame_limit(storage.DEFAULT_SETTINGS), 0)
            self.assertEqual(bot.frame_limit(dict(settings, fps_limit=30)), 30)
            click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=panel.sync_rect.center)
            panel.handle_event(click)
            self.assertEqual(panel.fps_text, "75")
            self.assertEqual(bot.frame_limit(panel.values()), 75)
            restored = bot.SettingsPanel(panel.values(), panel.rect)
            self.assertEqual(restored.fps_text, "75")
            restored.handle_event(click)
            self.assertEqual(restored.fps_text, "144")

    def test_legacy_mittens_does_not_overwrite_user_file(self):
        old = dict(storage.MITTENS, elo=9999, depth=20)
        custom = dict(old, name="Other")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "opponents.json"
            original = json.dumps([custom, old])
            path.write_text(original)
            self.assertEqual(storage.load_opponents(path), [custom, storage.MITTENS])
            self.assertEqual(path.read_text(), original)

    def test_bad_settings(self):
        data = storage.normalize(dict(adaptive_elo="x", flip_board="false",
                                      custom_time=float("nan"), custom_skill=99, extra=7))
        self.assertEqual(data["adaptive_elo"], storage.DEFAULT_SETTINGS["adaptive_elo"])
        self.assertFalse(data["flip_board"])
        self.assertEqual(data["custom_time"], .5)
        self.assertEqual(data["custom_skill"], 20)
        self.assertEqual(data["extra"], 7)

    def test_damaged_json_kept_intact(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data.json"
            path.write_text("{", encoding="utf-8")
            self.assertEqual(storage.load_settings(path), storage.DEFAULT_SETTINGS)
            self.assertTrue(storage.load_opponents(path))
            with self.assertRaises(ValueError):
                storage.save_settings({"flip_board": True}, path)
            self.assertEqual(path.read_text(), "{")

    def test_reject_invalid_opponent(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bots.json"
            opp = storage.DEFAULT_OPPONENTS[0]
            path.write_text(json.dumps([dict(opp, time="0"), dict(opp, skill=-1), opp]))
            self.assertEqual(storage.load_opponents(path), [opp])


class DisplayTests(unittest.TestCase):
    def test_all_squares_and_orientations(self):
        try:
            for size in (601, 700, 900):
                bot.set_board_size(size)
                for flipped in (True, False):
                    for collapsed in (True, False):
                        bot.set_board_offset(collapsed)
                        for sq in chess.SQUARES:
                            self.assertEqual(bot.xy_sq(*bot.sq_xy(sq, flipped), flipped), sq)
        finally:
            bot.set_layout(1250, 1)

    def test_mittens_portrait_at_both_sizes(self):
        for w, h, large in [(48, 48, False), (56, 56, False), (340, 238, True)]:
            screen = pygame.Surface((w, h), pygame.SRCALPHA)
            bot.artwork.draw_portrait(screen, "Mittens", (0, 0, w, h), large=large)
            self.assertEqual(screen.get_at((0, 0)).a, 0)
            self.assertGreater(screen.get_at((w // 2, h // 2)).r, 180)

    def test_large_menu(self):
        pygame.init()
        screen = pygame.Surface((1250, 900))
        opponents = storage.DEFAULT_OPPONENTS * 4
        for page in range(4):
            cards, controls, actions = bot.draw_menu(
                screen, opponents, storage.DEFAULT_SETTINGS, 0, (0, 0), page=page)
            self.assertEqual(len(cards), 13)
            rects = [r for r, _ in cards + controls] + list(actions.values())
            for i, rect in enumerate(rects):
                self.assertTrue(screen.get_rect().contains(rect))
                self.assertEqual(rect.collidelist(rects[:i]), -1)


class AppFlowTests(unittest.TestCase):
    def test_brilliant_survives_recapture_until_next_player_move(self):
        engine = Mock(options={})
        def evaluated_reply(move):
            result = chess.engine.PlayResult(chess.Move.from_uci(move), None)
            result.info = {"score": chess.engine.PovScore(chess.engine.Cp(0), True)}
            return result

        engine.play.side_effect = [
            evaluated_reply(move)
            for move in ("e7e5", "b8c6", "c6e5", "d7d6")
        ]
        engine.analyse.return_value = {"score": chess.engine.PovScore(chess.engine.Cp(0), True)}
        seen = {}
        draw = bot.draw_board

        def record(screen, board, *args, **kwargs):
            seen[len(board.move_stack)] = kwargs.get("brilliant_square")
            draw(screen, board, *args, **kwargs)

        def key(code):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code, unicode="", mod=0))

        def scenario():
            key(pygame.K_RETURN)
            yield
            for ply, move in enumerate(("e2e4", "d1h5", "h5e5", "g1f3"), start=1):
                for _ in range(6):
                    yield
                for square in (move[:2], move[2:]):
                    xy = bot.sq_xy(chess.parse_square(square), False)
                    pos = tuple(round(v * bot.UI_SCALE) for v in xy)
                    for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                        pygame.event.post(pygame.event.Event(event, pos=pos, button=1))
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    yield
                    if 2 * ply in seen:
                        break
                expected = chess.E5 if ply == 3 else None
                self.assertEqual(seen[2 * ply - 1], expected)
                self.assertEqual(seen[2 * ply], expected)
            seen.clear()
            key(pygame.K_u)
            yield
            self.assertEqual(seen[6], chess.E5)
            key(pygame.K_u)
            yield
            self.assertIsNone(seen[4])
            pygame.event.post(pygame.event.Event(pygame.QUIT))
            yield

        frames = scenario()
        with patch.object(bot.chess.engine.SimpleEngine, "popen_uci", return_value=engine), \
             patch.object(bot, "find_engine_path", return_value=__file__), \
             patch.object(bot, "load_opponents", return_value=[storage.MITTENS.copy()]), \
             patch.object(bot, "load_settings", return_value=storage.DEFAULT_SETTINGS.copy()), \
             patch.object(bot, "init_audio"), patch.object(bot, "draw_board", record), \
             patch.object(pygame.display, "get_desktop_sizes", return_value=[(1280, 720)]), \
             patch.object(pygame.display, "flip", side_effect=lambda: next(frames)):
            try:
                with self.assertRaises(SystemExit) as result:
                    bot.main()
                self.assertEqual(result.exception.code, 0)
            finally:
                bot.set_layout(1250, 1)

    def test_scaled_black_game_pause_undo_and_review(self):
        """Drive the production event loop at 720p with deterministic UCI replies."""
        engine = Mock(options={})
        engine.play.return_value = chess.engine.PlayResult(chess.Move.from_uci("e2e4"), None)
        engine.analyse.return_value = {"score": chess.engine.PovScore(chess.engine.Cp(20), True)}
        snapshots = []
        copied = []
        board_draw = bot.draw_board

        def record(screen, board, *args, **kwargs):
            snapshots.append(board.fen())
            board_draw(screen, board, *args, **kwargs)

        def key(code):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code, unicode="", mod=0))

        def click(point):
            pos = tuple(round(v * bot.UI_SCALE) for v in point)
            for event in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                pygame.event.post(pygame.event.Event(event, pos=pos, button=1))

        def expect(board):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if snapshots and snapshots[-1] == board.fen():
                    return
                yield
            self.fail(f"Expected {board.fen()}, got {snapshots[-1:]}")

        def scenario():
            start = chess.Board()
            start.push_san("e4")
            left = (bot.WIDTH - 1152) // 2
            click((left + 250, 560))
            yield
            key(pygame.K_RETURN)
            yield from expect(start)
            key(pygame.K_p)
            yield
            for sq in (chess.E7, chess.E5):
                click(bot.sq_xy(sq, True))
            deadline = time.monotonic() + .25
            while time.monotonic() < deadline:
                yield
            self.assertEqual(snapshots[-1], start.fen())
            key(pygame.K_p)
            yield
            for sq in (chess.E7, chess.E5):
                click(bot.sq_xy(sq, True))
            after = start.copy()
            after.push_san("e5")
            yield from expect(after)
            key(pygame.K_u)
            yield
            self.assertEqual(snapshots[-1], start.fen())
            click(bot.get_play_buttons()["resign"].center)
            yield
            click(bot.lobby.dialog_rects(bot.WIDTH)[1].center)
            yield
            click((bot.SIDEBAR_X + 120, 225))
            yield
            key(pygame.K_HOME)
            key(pygame.K_c)
            yield
            self.assertEqual(copied, [chess.STARTING_FEN])
            pygame.event.post(pygame.event.Event(pygame.QUIT))
            yield

        frames = scenario()
        with patch.object(bot.chess.engine.SimpleEngine, "popen_uci", return_value=engine), \
             patch.object(bot, "find_engine_path", return_value=__file__), \
             patch.object(bot, "load_opponents", return_value=[dict(storage.DEFAULT_OPPONENTS[0], blunder=0)]), \
             patch.object(bot, "load_settings", return_value=storage.DEFAULT_SETTINGS.copy()), \
             patch.object(bot, "init_audio"), patch.object(bot, "draw_board", record), \
             patch.object(bot, "copy_to_clipboard", side_effect=lambda fen: copied.append(fen) or True), \
             patch.object(pygame.display, "get_desktop_sizes", return_value=[(1280, 720)]), \
             patch.object(pygame.display, "flip", side_effect=lambda: next(frames)):
            try:
                with self.assertRaises(SystemExit) as result:
                    bot.main()
                self.assertEqual(result.exception.code, 0)
                engine.quit.assert_called_once()
            finally:
                bot.set_layout(1250, 1)


class ArtworkTests(unittest.TestCase):
    def test_cached_position_matches_fresh_render(self):
        pygame.init()
        bot.set_layout(1250, 1)
        board = chess.Board()
        screen = bot.Viewport(pygame.Surface((1250, 900)))
        for i in range(3):
            if i == 1:
                board.push_san("e4")
            for flipped in (False, True):
                for selected in (None, chess.E7):
                    options = dict(flipped=flipped, selected_square=selected,
                                   last_move=board.peek() if board.move_stack else None)
                    bot.draw_board(screen, board, **options)
                    screen.fill("black")
                    bot.draw_board(screen, board, **options)
                    fresh = pygame.Surface((1250, 900))
                    bot.draw_board(fresh, board, **options)
                    self.assertEqual(pygame.image.tobytes(screen.raw, "RGB"),
                                     pygame.image.tobytes(fresh, "RGB"))

    def test_theme_selection_and_persistence(self):
        from settings_ui import SettingsPanel, BOARD_THEMES
        panel = SettingsPanel(storage.DEFAULT_SETTINGS, (215, 30, 820, 840))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            for key, rect in panel.themes.items():
                panel.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
                self.assertEqual(panel.values()["board_theme"], key)
                storage.save_settings(panel.values(), path)
                loaded = storage.load_settings(path)
                self.assertEqual(loaded["board_theme"], key)
                try:
                    bot.apply_theme(loaded)
                    self.assertEqual((bot.WHITE_SQ, bot.BLACK_SQ), BOARD_THEMES[key][1:])
                finally:
                    bot.apply_theme(storage.DEFAULT_SETTINGS)
            self.assertEqual(storage.normalize({"board_theme": []})["board_theme"], "jade")

    def test_vector_sets_at_two_sizes(self):
        import artwork
        pygame.init()
        for scale in (.8, 1.5):
            try:
                bot.set_layout(1250, scale)
                surface = pygame.Surface((round(1250 * scale), round(900 * scale)))
                view = bot.Viewport(surface)
                bot.install_scaled_draw()
                for side in (True, False):
                    bot.draw_board(view, chess.Board(), flipped=side)
                    bot.draw_promotion_menu(view, side)
                for key in artwork.STYLES:
                    artwork.draw_portrait(view, key, (0, 0, 340, 238), large=True)
                    artwork.draw_portrait(view, key, (0, 0, 56, 56))
                # Both forelegs must survive display scaling at the bottom of the photo.
                for w, h in ((264, 290), (56, 56), (48, 48)):
                    image = artwork._tabby_portrait(round(w * scale), round(h * scale))
                    for fraction in (.27, .73):
                        pixel = image.get_at((round(image.get_width() * fraction),
                                              round(image.get_height() * .94)))
                        self.assertGreater(pixel.r, 150)
                        self.assertEqual(pixel.a, 255)
                self.assertEqual(artwork.identity({"name": "Other bot"}), "custom")
            finally:
                bot.set_layout(1250, 1)
