"""Regression coverage for the desktop session and UCI policies."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess.engine
import pygame
import bot
import engine_tools
import settings_store as storage
import ui_widgets as ui
from move_quality import sound_sacrifice


class EngineTests(unittest.TestCase):
    def test_path(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bot, "BASE_DIR", folder), \
                patch.object(bot.shutil, "which", return_value="/usr/bin/stockfish") as which:
            self.assertEqual(bot.find_engine_path(), "/usr/bin/stockfish")
            which.assert_called_once_with("stockfish")

    def test_resources(self):
        engine = Mock(options={"Threads": SimpleNamespace(min=1, max=32),
                               "Hash": SimpleNamespace(min=1, max=512)})
        for cpus, threads in ((None, 1), (2, 2), (32, 4)):
            with patch.object(os, "cpu_count", return_value=cpus):
                engine_tools.configure_resources(engine)
                engine.configure.assert_called_with({"Threads": threads, "Hash": 128})

    def test_weak_move_for_both_sides(self):
        board = chess.Board()
        for side in (True, False):
            board.turn = side
            moves = list(board.legal_moves)
            engine = Mock(options={})
            engine.analyse.return_value = [
                {"pv": [move], "score": chess.engine.PovScore(chess.engine.Cp(i), True)}
                for i, move in enumerate(moves)
            ]
            with patch.object(engine_tools.random, "choice", side_effect=lambda xs: xs[0]) as choice:
                engine_tools.weak_move(engine, board, .2, None)
                choice.assert_called_once_with((moves if side else moves[::-1])[:4])

    def test_auto_profile_and_empty_info(self):
        profile = dict(skill=6, depth=9, time=2, blunder=0)
        settings = dict(storage.DEFAULT_SETTINGS, white_bot_time=1)
        result = SimpleNamespace(move=chess.Move.from_uci("e2e4"), info=None)
        with patch.dict(bot.white_bot_result, gen=123), patch.object(bot, "engine_move", return_value=result) as play:
            bot.background_think(chess.Board(), Mock(), profile, 123, settings, auto=True)
            self.assertEqual(play.call_args.args[2:5], (6, 9, 1))
            self.assertEqual(bot.white_bot_result["move"], result.move)
            self.assertIsNone(bot.white_bot_result["score"])

    def test_sacrifice_thresholds(self):
        self.assertTrue(sound_sacrifice(0, -50, True))
        self.assertTrue(sound_sacrifice(0, 50, False))
        self.assertFalse(sound_sacrifice(0, 51, False))
        self.assertFalse(sound_sacrifice(300, 100, True))
        self.assertFalse(sound_sacrifice(None, 0, True))
        self.assertFalse(sound_sacrifice(0, None, False))


class SessionTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.addCleanup(ui.set_ui_scale, 1)
        with patch.object(bot, "load_opponents", return_value=[storage.MITTENS.copy()]), \
                patch.object(bot, "load_settings", return_value=storage.DEFAULT_SETTINGS.copy()):
            self.s = bot.GameSession(Mock(), Mock(), Mock(), False)
        self.s.begin_game(storage.MITTENS.copy())
        self.play = self.s.states["PLAYING"]

    def test_hidpi(self):
        for scale in (.8, 1.25, 1.5, 2):
            ui.set_ui_scale(scale)
            for font, text in ((ui.piece_font(50), "♞"), (ui.get_font(19), "Партия")):
                surface = font.render(text, True, "white")
                self.assertEqual(font.size(text), tuple(round(n / scale) for n in font.font.size(text)))
                self.assertEqual(surface.get_width(), round(surface.raw.get_width() / scale))
                self.assertEqual(surface.get_rect(center=(50, 50)).center, (50, 50))

    def test_missing_move(self):
        self.assertIn(self.play.reply(None), self.s.board.legal_moves)
        self.s.board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
        self.assertIsNone(self.play.reply(None))

    def test_animation_clears_hint(self):
        s = self.s
        s.game_state = "ANIMATING_PLAYER"
        s.current_move = chess.Move.from_uci("e2e4")
        s.anim_piece, s.anim_start, s.anim_end, s.current_move_san, s.current_is_capture = \
            bot.setup_animation(s.board, s.current_move, False)
        s.anim_progress = 1
        gen = s.hint_gen
        bot.hint_result.update(done=True, move=s.current_move)
        with patch.object(s, "start_bot_turn"), patch.object(bot, "play_sound"):
            self.play.update(.1)
        self.assertEqual(len(s.board.move_stack), 1)
        self.assertGreater(s.hint_gen, gen)
        self.assertIsNone(bot.hint_result["move"])

    def test_review_new_game_same_length(self):
        s = self.s
        review = s.states["REVIEW"]
        for sans in (["e4", "e5"], ["d4", "d5"]):
            board = chess.Board()
            for san in sans:
                board.push_san(san)
            s.begin_game(storage.MITTENS.copy(), custom_board=board,
                         loaded_start_fen=chess.STARTING_FEN, loaded_sans=sans)
            s.review_index = 2
            position = review.position()
            self.assertEqual(position.fen(), board.fen())
            self.assertIs(position, review.position())
            self.assertEqual(s.review_cache["key"], (chess.STARTING_FEN, 2, 2))
