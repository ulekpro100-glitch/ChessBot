![ChessBot PRO](docs/media/banner.png)

[![Release](https://img.shields.io/github/v/release/ulekpro100-glitch/ChessBot?style=flat-square&label=release&color=2ea44f)](https://github.com/ulekpro100-glitch/ChessBot/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-4c8bf5?style=flat-square)](#установка)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](#запуск-из-исходников)
[![License](https://img.shields.io/badge/license-GPLv3-6e7681?style=flat-square)](Copying.txt)

**ChessBot PRO** — шахматы на Python (pygame + python-chess) с движком Stockfish 19: партия против бота, разбор с оценкой каждого хода, график, точность, блестящие ходы и адаптивный соперник.

## Преимущества

- **Без подписок и платежей** — все функции бесплатны, платных тарифов и скрытых ограничений нет.
- **Всё считается локально** — бот, оценка позиции, подсказки и разбор партии работают на вашем компьютере.
- **Работает без интернета** — после установки сеть не нужна: движок, анализ и игра полностью офлайн.
- **Без аккаунтов и рекламы** — не нужно регистрироваться, ничего не собирается и не отправляется.
- **Открытый код** — исходники игры и движка лежат в репозитории (GPLv3).

## Установка

**Windows** — PowerShell, Python не нужен:

```powershell
irm https://raw.githubusercontent.com/ulekpro100-glitch/ChessBot/master/install.ps1 | iex
```

Игра установится в `%LOCALAPPDATA%\ChessBot`, на рабочем столе появится ярлык `ChessBot`.

**Linux / macOS** — терминал, нужен Python 3.10+:

```bash
curl -fsSL https://raw.githubusercontent.com/ulekpro100-glitch/ChessBot/master/install.sh | bash
```

Игра установится в `~/.local/share/ChessBot`, появится команда `chessbot`. Зависимости ставятся автоматически в `.venv` внутри папки игры.

<details>
<summary>Скачать вручную</summary>

Готовые архивы лежат в [Releases](https://github.com/ulekpro100-glitch/ChessBot/releases/latest):

- **Windows x64** — `ChessBot-v1.0.0-windows-x64.zip`: распаковать и запустить `ChessBot.exe`.
- **Linux x64** — `ChessBot-v1.0.0-linux-x64.zip`: распаковать и запустить `./start_game.sh`.
- **macOS Intel + Apple Silicon** — `ChessBot-v1.0.0-macos-universal.zip`: распаковать и запустить `./start_game.sh`.

</details>

## Демо

![Демо](docs/media/demo.gif)

## Возможности

- **Игра против бота** — 11 уровней (100–9999 ELO), адаптивный бот (ELO меняется по результатам партий) и «Свой уровень» (Skill, глубина, время, процент зевков).
- **Полный экран в нативном разрешении** — без чёрных полей, интерфейс и шрифты масштабируются под монитор (`F11`).
- **Гибкая панель отчёта** — тяните границу между доской и панелью влево-вправо; кнопка `×` скрывает панель, доска центрируется, кнопка `✓` возвращает панель.
- **Контроль времени** — без таймера, 1+0, 2+1, 3+2, 5+3, 10+5 с инкрементом, пауза.
- **Управление** — клик или перетаскивание фигур, очередь ходов (средняя кнопка мыши), стрелки (ПКМ), инспекция ходов соперника.
- **Блестящие ходы** — жертва фигуры с шахом или взятием получает значок `!!` рядом с фигурой.
- **Подсказка и отмена** — `H` и `U`.
- **Оценка позиции** — в реальном времени, с полосой перевеса.
- **Разбор партии** — оценка каждого хода, пометки `!! ! ?! ? ??`, точность сторон, график оценки, переход по ошибкам, лучший ход стрелкой.
- **Экспорт и загрузка** — PGN, копирование FEN, загрузка позиции из PGN или FEN.
- **Настройки** — `settings.json`, панель в меню или отдельное окно `settings_app.py`; список соперников в `opponents.json`.
- **Пасхалка** — иногда после хода включается «режим лазеров».

## Скриншоты

| Игра | Скрытая панель |
|---|---|
| ![Игра](docs/media/game.png) | ![Скрытая панель](docs/media/collapsed.png) |
| **Разбор партии** | **Блестящий ход** |
| ![Разбор](docs/media/review.png) | ![Блестящий ход](docs/media/brilliant.png) |
| **Выбор соперника** | **После партии** |
| ![Меню](docs/media/menu.png) | ![После партии](docs/media/postgame.png) |

## Управление

| Действие | Клавиша / мышь |
|---|---|
| Ход | ЛКМ по фигуре и полю, либо перетаскивание |
| Очередь ходов | Зажать среднюю кнопку мыши, отпустить — запуск |
| Стрелки | ПКМ с перетаскиванием |
| Инспекция ходов чёрных | Клик по чёрной фигуре |
| Отмена хода | `U` |
| Подсказка | `H` |
| Пауза таймера | `P` |
| Переворот доски | `F` |
| Полный экран / окно | `F11` |
| Авто-игра (два бота) | `G` + `J` |
| Копировать FEN | `C` |
| Сохранить PGN | `Ctrl+S` |
| Разбор: ходы / назад | `←` / `→`, `R` |
| Скрыть / показать панель отчёта | кнопка `×` / `✓` справа сверху |
| Отмена выбора при превращении | `Esc` |

## Движок Stockfish

В основе — Stockfish 19. В исходниках (`src/engine.cpp`, `src/search.cpp`) добавлена опция `Draw Score` (избегание ничьих). Если бинарник собран без неё, бот всё равно работает: настройка «избегать ничьих» дополнительно применяется эвристикой исключения повторений.

Пересборка движка (если есть компилятор):

```bash
cd src
make -j build ARCH=x86-64-modern
```

Готовый бинарник положить в корень проекта как `stockfish.exe` (Windows) или `stockfish` (Linux/macOS).

## Запуск из исходников

1. Установите Python 3.10+.
2. Запустите `start_game.bat` (Windows) или `./start_game.sh` (Linux/macOS) — зависимости установятся из `requirements.txt`.
   Или вручную:

   ```bash
   pip install -r requirements.txt
   python bot.py
   ```

3. `stockfish.exe` (или `stockfish`) должен лежать рядом с `bot.py`.

Отдельное окно настроек: `python settings_app.py`.

## Структура

- `bot.py` — интерфейс и логика игры.
- `settings_store.py` — настройки и `opponents.json`.
- `settings_ui.py`, `ui_widgets.py` — панель настроек и UI-элементы.
- `settings_app.py` — отдельное окно настроек.
- `install.ps1`, `install.sh` — установка одной командой.
- `start_game.bat`, `start_game.sh` — запуск из исходников.
- `settings.json`, `opponents.json` — данные пользователя.
- `games/` — сохранённые PGN (создаётся при сохранении).
- `src/` — исходники Stockfish (GPLv3, см. `Copying.txt`).

## Проверка

```bash
python -m unittest -v test_bot.py
```

## Лицензия

Проект использует Stockfish (GNU GPL v3, см. `Copying.txt`). Исходники движка в `src/` распространяются на тех же условиях.
