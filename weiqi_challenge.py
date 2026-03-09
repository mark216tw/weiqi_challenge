import math
import random
import ctypes
import os
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import messagebox, ttk


GAME_NAME = "圍棋大挑戰"
BOARD_OPTIONS = (9, 13, 19)
AI_LEVELS = ("easy", "normal", "hard")
AI_LEVEL_LABELS = {"easy": "簡單", "normal": "普通", "hard": "困難"}
AI_LABEL_TO_LEVEL = {label: level for level, label in AI_LEVEL_LABELS.items()}
CELL_SIZE = 36
MARGIN = 34
STONE_RATIO = 0.42
KOMI = 6.5
MAX_HISTORY = 400
INTRO_FRAMES = 16
UNDO_LIMIT_PVP = 8
UNDO_LIMIT_AI = 5

BG_COLOR = "#efe0b8"
WOOD_LIGHT = "#f7ebc9"
WOOD_DARK = "#bc8c4a"
LINE_COLOR = "#4f3318"
STAR_COLOR = "#5d3d1a"
PANEL_BG = "#f5ecd4"
BLACK_COLOR = "#111111"
WHITE_COLOR = "#f7f7f2"
HIGHLIGHT_COLOR = "#b3472f"
SWEEP_COLOR = "#f3d591"
CARD_BG = "#f9f1dc"
CARD_BORDER = "#d8bb87"

STAR_POINTS = {
    9: [2, 4, 6],
    13: [3, 6, 9],
    19: [3, 9, 15],
}


class GoGame:
    def __init__(self, size=9, ai_enabled=False, ai_level="normal"):
        self.size = size
        self.ai_enabled = ai_enabled
        self.ai_level = ai_level
        self.reset()

    def reset(self):
        self.board = [[0 for _ in range(self.size)] for _ in range(self.size)]
        self.current_player = 1
        self.captures = {1: 0, 2: 0}
        self.previous_board_hash = None
        self.last_move = None
        self.pass_count = 0
        self.game_over = False
        self.winner_text = ""
        self.status = "黑子先手，請落子。"
        self.history = []
        self.undo_used = 0

    def clone_board(self):
        return [row[:] for row in self.board]

    def snapshot(self):
        return {
            "board": self.clone_board(),
            "current_player": self.current_player,
            "captures": dict(self.captures),
            "previous_board_hash": self.previous_board_hash,
            "last_move": self.last_move,
            "pass_count": self.pass_count,
            "game_over": self.game_over,
            "winner_text": self.winner_text,
            "status": self.status,
            "undo_used": self.undo_used,
        }

    def restore_snapshot(self, state):
        self.board = [row[:] for row in state["board"]]
        self.current_player = state["current_player"]
        self.captures = dict(state["captures"])
        self.previous_board_hash = state["previous_board_hash"]
        self.last_move = state["last_move"]
        self.pass_count = state["pass_count"]
        self.game_over = state["game_over"]
        self.winner_text = state["winner_text"]
        self.status = state["status"]
        self.undo_used = state["undo_used"]

    def push_history(self):
        self.history.append(self.snapshot())
        if len(self.history) > MAX_HISTORY:
            self.history.pop(0)

    def undo(self, steps=1):
        if steps <= 0 or not self.history:
            return False
        steps = min(steps, len(self.history))
        target = None
        for _ in range(steps):
            target = self.history.pop()
        if target is None:
            return False
        self.restore_snapshot(target)
        return True

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def neighbors(self, row, col):
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = row + dr, col + dc
            if self.in_bounds(nr, nc):
                yield nr, nc

    def board_hash(self, board=None):
        target = board if board is not None else self.board
        return tuple(tuple(row) for row in target)

    def collect_group(self, row, col, board=None):
        board = board if board is not None else self.board
        color = board[row][col]
        stack = [(row, col)]
        seen = {(row, col)}
        group = []
        liberties = set()

        while stack:
            cr, cc = stack.pop()
            group.append((cr, cc))
            for nr, nc in self.neighbors(cr, cc):
                value = board[nr][nc]
                if value == 0:
                    liberties.add((nr, nc))
                elif value == color and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    stack.append((nr, nc))

        return group, liberties

    def remove_captured_stones(self, board, player):
        opponent = 3 - player
        removed = 0
        checked = set()

        for row in range(self.size):
            for col in range(self.size):
                if board[row][col] != opponent or (row, col) in checked:
                    continue
                group, liberties = self.collect_group(row, col, board)
                checked.update(group)
                if liberties:
                    continue
                for gr, gc in group:
                    board[gr][gc] = 0
                removed += len(group)

        return removed

    def is_legal_move(self, row, col, player, previous_board_hash=None):
        if not self.in_bounds(row, col) or self.board[row][col] != 0:
            return False, None, 0

        test_board = self.clone_board()
        test_board[row][col] = player
        captured = self.remove_captured_stones(test_board, player)
        _, liberties = self.collect_group(row, col, test_board)
        if not liberties:
            return False, None, 0

        compare_hash = self.previous_board_hash if previous_board_hash is None else previous_board_hash
        new_hash = self.board_hash(test_board)
        if compare_hash is not None and new_hash == compare_hash:
            return False, None, 0

        return True, test_board, captured

    def play_move(self, row, col):
        if self.game_over:
            return False, "遊戲已結束，請重新開始。"

        legal, test_board, captured = self.is_legal_move(row, col, self.current_player)
        if not legal:
            if not self.in_bounds(row, col):
                return False, "位置超出棋盤。"
            if self.board[row][col] != 0:
                return False, "這個位置已經有棋子。"
            retry_board = self.clone_board()
            retry_board[row][col] = self.current_player
            self.remove_captured_stones(retry_board, self.current_player)
            _, liberties = self.collect_group(row, col, retry_board)
            if not liberties:
                return False, "禁著：不能下自殺棋。"
            return False, "禁著：這步會形成打劫。"
        if test_board is None:
            return False, "落子失敗。"

        self.push_history()
        old_hash = self.board_hash()
        self.board = test_board
        self.previous_board_hash = old_hash
        self.captures[self.current_player] += captured
        self.last_move = (row, col)
        self.pass_count = 0

        turn_name = "黑子" if self.current_player == 1 else "白子"
        if captured:
            self.status = f"{turn_name} 落在 {self.format_point(row, col)}，提掉 {captured} 子。"
        else:
            self.status = f"{turn_name} 落在 {self.format_point(row, col)}。"

        self.current_player = 3 - self.current_player
        return True, self.status

    def pass_turn(self):
        if self.game_over:
            return
        self.push_history()
        player_name = "黑子" if self.current_player == 1 else "白子"
        self.pass_count += 1
        self.last_move = None
        self.status = f"{player_name} 選擇虛手。"
        if self.pass_count >= 2:
            self.finish_game(record_history=False)
            return
        self.current_player = 3 - self.current_player

    def finish_game(self, record_history=True):
        if record_history:
            self.push_history()

        black_territory, white_territory = self.estimate_territory()
        black_stones = sum(cell == 1 for row in self.board for cell in row)
        white_stones = sum(cell == 2 for row in self.board for cell in row)

        black_score = black_stones + black_territory + self.captures[1]
        white_score = white_stones + white_territory + self.captures[2] + KOMI

        self.game_over = True
        if math.isclose(black_score, white_score, abs_tol=1e-9):
            result = "平手"
        elif black_score > white_score:
            result = "黑子獲勝"
        else:
            result = "白子獲勝"

        self.winner_text = f"{result}｜黑 {black_score:.1f} 分 vs 白 {white_score:.1f} 分"
        self.status = self.winner_text

    def estimate_territory(self):
        visited = set()
        territory = {1: 0, 2: 0}

        for row in range(self.size):
            for col in range(self.size):
                if self.board[row][col] != 0 or (row, col) in visited:
                    continue

                stack = [(row, col)]
                region = []
                borders = set()
                visited.add((row, col))

                while stack:
                    cr, cc = stack.pop()
                    region.append((cr, cc))
                    for nr, nc in self.neighbors(cr, cc):
                        value = self.board[nr][nc]
                        if value == 0 and (nr, nc) not in visited:
                            visited.add((nr, nc))
                            stack.append((nr, nc))
                        elif value in (1, 2):
                            borders.add(value)

                if len(borders) == 1:
                    territory[next(iter(borders))] += len(region)

        return territory[1], territory[2]

    def format_point(self, row, col):
        return f"({col + 1}, {row + 1})"

    def board_metrics(self):
        black_territory, white_territory = self.estimate_territory()
        black_stones = sum(cell == 1 for row in self.board for cell in row)
        white_stones = sum(cell == 2 for row in self.board for cell in row)
        black_score = black_stones + black_territory + self.captures[1]
        white_score = white_stones + white_territory + self.captures[2] + KOMI
        return {
            "black_territory": black_territory,
            "white_territory": white_territory,
            "black_stones": black_stones,
            "white_stones": white_stones,
            "black_score": black_score,
            "white_score": white_score,
        }

    def ai_move(self):
        move = self.choose_ai_move(self.current_player)
        if move is None:
            self.pass_turn()
            return False

        row, col = move
        ok, _ = self.play_move(row, col)
        return ok

    def choose_ai_move(self, player):
        candidates = self.generate_ai_candidates(player)
        if not candidates:
            return None

        if self.ai_level == "easy":
            top_limit = 4 if self.size <= 9 else 3
            search_depth = 1
        elif self.ai_level == "hard":
            top_limit = 12 if self.size <= 9 else 10 if self.size <= 13 else 8
            search_depth = 3 if self.size <= 9 else 2
        else:
            top_limit = 10 if self.size <= 9 else 8 if self.size <= 13 else 6
            search_depth = 2 if self.size <= 13 else 1

        if self.ai_level == "easy":
            pool = candidates[: max(2, min(top_limit, len(candidates)))]
            if pool:
                return random.choice(pool)[1:]

        best_score = float("-inf")
        best_move = None

        for _, row, col in candidates[:top_limit]:
            state = self.snapshot()
            history_len = len(self.history)
            ok, _ = self.play_move(row, col)
            if not ok:
                self.restore_snapshot(state)
                self.history = self.history[:history_len]
                continue

            score = self.minimax(
                depth=search_depth - 1,
                player=3 - player,
                maximizing=False,
                alpha=float("-inf"),
                beta=float("inf"),
                ai_player=player,
            )
            self.restore_snapshot(state)
            self.history = self.history[:history_len]

            if score > best_score:
                best_score = score
                best_move = (row, col)

        return best_move

    def minimax(self, depth, player, maximizing, alpha, beta, ai_player):
        candidates = self.generate_ai_candidates(player)
        if depth <= 0 or not candidates:
            return self.evaluate_board(ai_player)

        if self.ai_level == "hard":
            branch_limit = 8 if self.size <= 9 else 6 if self.size <= 13 else 5
        elif self.ai_level == "easy":
            branch_limit = 3
        else:
            branch_limit = 6 if self.size <= 9 else 5 if self.size <= 13 else 4

        if maximizing:
            value = float("-inf")
            for _, row, col in candidates[:branch_limit]:
                state = self.snapshot()
                history_len = len(self.history)
                ok, _ = self.play_move(row, col)
                if not ok:
                    self.restore_snapshot(state)
                    self.history = self.history[:history_len]
                    continue
                score = self.minimax(depth - 1, 3 - player, False, alpha, beta, ai_player)
                self.restore_snapshot(state)
                self.history = self.history[:history_len]
                value = max(value, score)
                alpha = max(alpha, value)
                if beta <= alpha:
                    break
            return value if value != float("-inf") else self.evaluate_board(ai_player)

        value = float("inf")
        for _, row, col in candidates[:branch_limit]:
            state = self.snapshot()
            history_len = len(self.history)
            ok, _ = self.play_move(row, col)
            if not ok:
                self.restore_snapshot(state)
                self.history = self.history[:history_len]
                continue
            score = self.minimax(depth - 1, 3 - player, True, alpha, beta, ai_player)
            self.restore_snapshot(state)
            self.history = self.history[:history_len]
            value = min(value, score)
            beta = min(beta, value)
            if beta <= alpha:
                break
        return value if value != float("inf") else self.evaluate_board(ai_player)

    def generate_ai_candidates(self, player):
        moves = []
        occupied = any(cell != 0 for row in self.board for cell in row)
        center = (self.size - 1) / 2

        for row in range(self.size):
            for col in range(self.size):
                if self.board[row][col] != 0:
                    continue
                if occupied and not self.has_local_activity(row, col):
                    continue

                legal, test_board, captured = self.is_legal_move(row, col, player)
                if not legal or test_board is None:
                    continue

                score = self.static_move_score(row, col, player, test_board, captured, center)
                moves.append((score, row, col))

        moves.sort(reverse=True)
        return moves

    def static_move_score(self, row, col, player, board_after, captured, center):
        score = 0.0
        score += captured * 28
        score += self.connection_bonus(row, col, player) * 3
        score += self.cutoff_bonus(row, col, player) * 2.5
        score += self.pressure_bonus(row, col, player) * 2.2
        score += self.liberty_bonus(row, col, board_after, player)
        score += self.territory_influence(row, col, player)
        if self.ai_level == "hard":
            score += self.shape_bonus(row, col, player) * 1.8
        score -= (abs(row - center) + abs(col - center)) * 0.7
        noise = 2.0 if self.ai_level == "easy" else 0.8 if self.ai_level == "normal" else 0.25
        score += random.uniform(0, noise)
        return score

    def has_local_activity(self, row, col):
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                nr, nc = row + dr, col + dc
                if self.in_bounds(nr, nc) and self.board[nr][nc] != 0:
                    return True
        return False

    def connection_bonus(self, row, col, player):
        friendly = 0
        diagonal = 0
        for nr, nc in self.neighbors(row, col):
            if self.board[nr][nc] == player:
                friendly += 1
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            nr, nc = row + dr, col + dc
            if self.in_bounds(nr, nc) and self.board[nr][nc] == player:
                diagonal += 1
        return friendly * 2 + diagonal

    def pressure_bonus(self, row, col, player):
        bonus = 0
        opponent = 3 - player
        for nr, nc in self.neighbors(row, col):
            if self.board[nr][nc] != opponent:
                continue
            _, liberties = self.collect_group(nr, nc)
            if len(liberties) == 1:
                bonus += 9
            elif len(liberties) == 2:
                bonus += 4
        return bonus

    def cutoff_bonus(self, row, col, player):
        bonus = 0
        opponent = 3 - player
        for dr, dc in ((-1, 0), (1, 0)):
            a = (row + dr, col + dc)
            b = (row - dr, col - dc)
            if self.in_bounds(*a) and self.in_bounds(*b):
                if self.board[a[0]][a[1]] == opponent and self.board[b[0]][b[1]] == opponent:
                    bonus += 2
        for dr, dc in ((0, -1), (0, 1)):
            a = (row + dr, col + dc)
            b = (row - dr, col - dc)
            if self.in_bounds(*a) and self.in_bounds(*b):
                if self.board[a[0]][a[1]] == opponent and self.board[b[0]][b[1]] == opponent:
                    bonus += 2
        return bonus

    def liberty_bonus(self, row, col, board_after, player):
        _, liberties = self.collect_group(row, col, board_after)
        return min(len(liberties), 4) * 2.4

    def territory_influence(self, row, col, player):
        bonus = 0
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                nr, nc = row + dr, col + dc
                if not self.in_bounds(nr, nc) or self.board[nr][nc] == 0:
                    continue
                distance = abs(dr) + abs(dc)
                if distance == 0:
                    continue
                if self.board[nr][nc] == player:
                    bonus += 1.8 / distance
                else:
                    bonus += 1.2 / distance
        return bonus

    def shape_bonus(self, row, col, player):
        bonus = 0
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            nr, nc = row + dr, col + dc
            if self.in_bounds(nr, nc) and self.board[nr][nc] == player:
                bonus += 1
        edge_distance = min(row, col, self.size - 1 - row, self.size - 1 - col)
        if edge_distance == 0:
            bonus -= 1.2
        elif edge_distance == 1:
            bonus -= 0.4
        return bonus

    def evaluate_board(self, ai_player):
        metrics = self.board_metrics()
        ai_score = metrics["black_score"] if ai_player == 1 else metrics["white_score"]
        enemy_score = metrics["white_score"] if ai_player == 1 else metrics["black_score"]
        score = (ai_score - enemy_score) * 12

        ai_liberties = 0
        enemy_liberties = 0
        seen = set()
        for row in range(self.size):
            for col in range(self.size):
                stone = self.board[row][col]
                if stone == 0 or (row, col) in seen:
                    continue
                group, liberties = self.collect_group(row, col)
                for point in group:
                    seen.add(point)
                if stone == ai_player:
                    ai_liberties += len(liberties)
                    if len(liberties) == 1:
                        score -= len(group) * 7
                else:
                    enemy_liberties += len(liberties)
                    if len(liberties) == 1:
                        score += len(group) * 7

        score += (ai_liberties - enemy_liberties) * 0.8
        if self.current_player == ai_player:
            score += 1.2
        return score


class GoApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(GAME_NAME)
        self.root.configure(bg=BG_COLOR)
        self.root.resizable(False, False)
        self.configure_window_icon()

        self.style = ttk.Style()
        self.style.theme_use("clam")

        self.mode_var = tk.StringVar(value="ai")
        self.size_var = tk.StringVar(value="9")
        self.ai_level_var = tk.StringVar(value=AI_LEVEL_LABELS["normal"])
        self.undo_limit_pvp_var = tk.StringVar(value=str(UNDO_LIMIT_PVP))
        self.undo_limit_ai_var = tk.StringVar(value=str(UNDO_LIMIT_AI))
        self.status_var = tk.StringVar(value="準備開始新對局。")
        self.score_var = tk.StringVar(value="")
        self.undo_var = tk.StringVar(value="")

        self.game = GoGame(size=int(self.size_var.get()), ai_enabled=True, ai_level=AI_LABEL_TO_LEVEL[self.ai_level_var.get()])
        self.canvas_size = MARGIN * 2 + CELL_SIZE * (self.game.size - 1)
        self.ai_job = None
        self.intro_frame = INTRO_FRAMES
        self.animating = False

        self.build_ui()
        self.start_new_game()
        self.center_window()

    def resource_path(self, relative_path):
        base_path = getattr(sys, "_MEIPASS", os.path.abspath(os.path.dirname(__file__)))
        return os.path.join(base_path, relative_path)

    def configure_window_icon(self):
        icon_path = self.resource_path(os.path.join("assets", "game_icon.ico"))
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except tk.TclError:
                pass

    def center_window(self):
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()

        left = 0
        top = 0
        work_width = self.root.winfo_screenwidth()
        work_height = self.root.winfo_screenheight()

        if os.name == "nt":
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
                left = rect.left
                top = rect.top
                work_width = rect.right - rect.left
                work_height = rect.bottom - rect.top

        x = left + max(0, (work_width - width) // 2)
        y = top + max(0, (work_height - height) // 2)
        self.root.geometry(f"+{x}+{y}")

    def build_ui(self):
        container = tk.Frame(self.root, bg=BG_COLOR, padx=12, pady=12)
        container.pack()

        board_frame = tk.Frame(container, bg=WOOD_DARK, padx=6, pady=6)
        board_frame.grid(row=0, column=0, sticky="n")

        self.canvas = tk.Canvas(
            board_frame,
            width=self.canvas_size,
            height=self.canvas_size,
            bg=WOOD_LIGHT,
            highlightthickness=0,
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_board_click)

        side = tk.Frame(container, bg=PANEL_BG, width=300, padx=10, pady=10)
        side.grid(row=0, column=1, padx=(12, 0), sticky="ns")
        side.grid_propagate(False)

        header_row = tk.Frame(side, bg=PANEL_BG)
        header_row.pack(fill="x", pady=(0, 6))
        tk.Label(header_row, text=GAME_NAME, font=("Microsoft JhengHei", 17, "bold"), bg=PANEL_BG, fg=LINE_COLOR).pack(side="left")
        tk.Label(header_row, text="單機版", font=("Microsoft JhengHei", 10), bg=PANEL_BG, fg="#6c5131").pack(side="right", pady=(3, 0))

        top_row = tk.Frame(side, bg=PANEL_BG)
        top_row.pack(fill="x", pady=(0, 6))

        mode_box = tk.Frame(top_row, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        mode_box.pack(side="left", fill="both", expand=True, padx=(0, 4))
        tk.Label(mode_box, text="模式", font=("Microsoft JhengHei", 11, "bold"), bg=CARD_BG, fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        ttk.Radiobutton(mode_box, text="人機對戰", variable=self.mode_var, value="ai").pack(anchor="w")
        ttk.Radiobutton(mode_box, text="雙人對戰", variable=self.mode_var, value="pvp").pack(anchor="w")

        setting_box = tk.Frame(top_row, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        setting_box.pack(side="left", fill="both", expand=True, padx=(4, 0))
        tk.Label(setting_box, text="設定", font=("Microsoft JhengHei", 11, "bold"), bg=CARD_BG, fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        setting_grid = tk.Frame(setting_box, bg=CARD_BG)
        setting_grid.pack(fill="x")
        tk.Label(setting_grid, text="棋盤", font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=LINE_COLOR).grid(row=0, column=0, sticky="w")
        ttk.Combobox(setting_grid, textvariable=self.size_var, values=tuple(str(size) for size in BOARD_OPTIONS), state="readonly", width=5).grid(row=0, column=1, sticky="e", padx=(6, 0), pady=(0, 4))
        tk.Label(setting_grid, text="AI", font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=LINE_COLOR).grid(row=1, column=0, sticky="w")
        ttk.Combobox(setting_grid, textvariable=self.ai_level_var, values=tuple(AI_LEVEL_LABELS[level] for level in AI_LEVELS), state="readonly", width=5).grid(row=1, column=1, sticky="e", padx=(6, 0))

        undo_box = tk.Frame(side, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        undo_box.pack(fill="x", pady=(0, 6))
        tk.Label(undo_box, text="悔棋", font=("Microsoft JhengHei", 11, "bold"), bg=CARD_BG, fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        undo_row = tk.Frame(undo_box, bg=CARD_BG)
        undo_row.pack(fill="x")
        tk.Label(undo_row, text="人機", font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=LINE_COLOR).pack(side="left")
        ttk.Combobox(undo_row, textvariable=self.undo_limit_ai_var, values=tuple(str(i) for i in range(0, 21)), state="readonly", width=3).pack(side="left", padx=(4, 8))
        tk.Label(undo_row, text="雙人", font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=LINE_COLOR).pack(side="left")
        ttk.Combobox(undo_row, textvariable=self.undo_limit_pvp_var, values=tuple(str(i) for i in range(0, 21)), state="readonly", width=3).pack(side="left", padx=(4, 0))

        button_row = tk.Frame(side, bg=PANEL_BG)
        button_row.pack(fill="x", pady=(0, 6))
        ttk.Button(button_row, text="新對局", command=self.start_new_game).pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.undo_button = ttk.Button(button_row, text="悔棋", command=self.undo_move)
        self.undo_button.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(button_row, text="虛手", command=self.pass_turn).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(button_row, text="計分", command=self.finish_game).pack(side="left", fill="x", expand=True, padx=(4, 0))

        status_card = tk.Frame(side, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        status_card.pack(fill="x", pady=(0, 6))
        info_grid = tk.Frame(status_card, bg=CARD_BG)
        info_grid.pack(fill="x")
        info_grid.grid_columnconfigure(0, weight=1)
        info_grid.grid_columnconfigure(1, weight=1)

        tk.Label(status_card, text="對局資訊", font=("Microsoft JhengHei", 11, "bold"), bg=CARD_BG, fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        self.turn_label = tk.Label(info_grid, text="", font=("Microsoft JhengHei", 12, "bold"), bg=CARD_BG, fg=BLACK_COLOR, anchor="w")
        self.turn_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.undo_label = tk.Label(info_grid, textvariable=self.undo_var, font=("Microsoft JhengHei", 10), bg=CARD_BG, fg="#7a4b1f", justify="left", anchor="w")
        self.undo_label.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        self.capture_label = tk.Label(info_grid, text="", font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=LINE_COLOR, justify="left", anchor="w")
        self.capture_label.grid(row=2, column=0, sticky="nw", padx=(0, 6))
        self.score_label = tk.Label(info_grid, textvariable=self.score_var, font=("Microsoft JhengHei", 10), bg=CARD_BG, fg=HIGHLIGHT_COLOR, justify="left", anchor="w", wraplength=128)
        self.score_label.grid(row=2, column=1, sticky="nw")
        message_card = tk.Frame(side, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        message_card.pack(fill="x", pady=(0, 6))
        tk.Label(message_card, text="訊息", font=("Microsoft JhengHei", 11, "bold"), bg=CARD_BG, fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        self.status_label = tk.Label(message_card, textvariable=self.status_var, font=("Microsoft JhengHei", 10), bg=CARD_BG, fg="#325b50", justify="left", wraplength=272, anchor="w")
        self.status_label.pack(fill="x")

        footer = tk.Frame(side, bg="#eadbb8", highlightbackground=CARD_BORDER, highlightthickness=1, padx=8, pady=6)
        footer.pack(fill="x")
        tk.Label(footer, text="規則摘要", font=("Microsoft JhengHei", 11, "bold"), bg="#eadbb8", fg=LINE_COLOR).pack(anchor="w", pady=(0, 4))
        tk.Label(
            footer,
            text="黑先｜白貼 6.5｜雙虛手自動計分｜支援提子/打劫/禁自殺",
            font=("Microsoft JhengHei", 9),
            bg="#eadbb8",
            fg="#5f4d33",
            justify="left",
            wraplength=272,
            anchor="w",
        ).pack(fill="x")

    def cancel_ai_job(self):
        if self.ai_job is not None:
            self.root.after_cancel(self.ai_job)
            self.ai_job = None

    def undo_limit(self):
        if self.game.ai_enabled:
            return int(self.undo_limit_ai_var.get())
        return int(self.undo_limit_pvp_var.get())

    def undo_used(self):
        return self.game.undo_used

    def undo_remaining(self):
        return max(0, self.undo_limit() - self.undo_used())

    def undo_status_text(self):
        mode = "人機" if self.game.ai_enabled else "雙人"
        return f"{mode}悔棋剩餘：{self.undo_remaining()} / {self.undo_limit()}"

    def start_new_game(self):
        self.cancel_ai_job()
        size = int(self.size_var.get())
        ai_enabled = self.mode_var.get() == "ai"
        ai_level = AI_LABEL_TO_LEVEL[self.ai_level_var.get()]
        self.game = GoGame(size=size, ai_enabled=ai_enabled, ai_level=ai_level)
        self.canvas_size = MARGIN * 2 + CELL_SIZE * (self.game.size - 1)
        self.canvas.config(width=self.canvas_size, height=self.canvas_size)
        self.status_var.set("人機對戰開始，玩家執黑。" if ai_enabled else "雙人對戰開始，黑子先手。")
        self.undo_var.set(self.undo_status_text())
        self.intro_frame = INTRO_FRAMES
        self.animating = False
        self.refresh()

    def animate_opening(self):
        self.draw_board()
        if self.intro_frame >= INTRO_FRAMES:
            self.animating = False
            self.status_var.set("人機對戰開始，玩家執黑。" if self.game.ai_enabled else "雙人對戰開始，黑子先手。")
            self.refresh()
            return
        self.intro_frame += 1
        self.ai_job = self.root.after(45, self.animate_opening)

    def on_board_click(self, event):
        if self.animating or self.game.game_over:
            return
        if self.game.ai_enabled and self.game.current_player == 2:
            return

        point = self.pixel_to_grid(event.x, event.y)
        if point is None:
            return

        row, col = point
        ok, msg = self.game.play_move(row, col)
        self.status_var.set(msg)
        self.refresh()

        if ok and self.game.ai_enabled and not self.game.game_over and self.game.current_player == 2:
            self.cancel_ai_job()
            self.ai_job = self.root.after(260, self.run_ai_turn)

    def run_ai_turn(self):
        self.ai_job = None
        if self.animating or self.game.game_over or self.game.current_player != 2:
            return
        moved = self.game.ai_move()
        if moved:
            self.status_var.set(f"電腦已落子。{self.game.status}")
        else:
            self.status_var.set("電腦選擇虛手。")
        self.refresh()
        if self.game.game_over:
            messagebox.showinfo(GAME_NAME, self.game.winner_text)

    def undo_move(self):
        if self.animating:
            return
        self.cancel_ai_job()

        if self.undo_remaining() <= 0:
            messagebox.showinfo(GAME_NAME, "本局悔棋次數已用完。")
            self.status_var.set("本局悔棋次數已用完。")
            self.refresh()
            return

        if not self.game.history:
            self.status_var.set("目前沒有可悔的步數。")
            messagebox.showinfo(GAME_NAME, "目前沒有可悔的步數。")
            self.refresh()
            return

        steps = 1
        if self.game.ai_enabled:
            steps = 2 if self.game.current_player == 1 and len(self.game.history) >= 2 else 1

        prompt = "要悔棋嗎？"
        if self.game.ai_enabled and steps == 2:
            prompt = "要悔棋嗎？這會回退玩家與電腦各一步。"
        if not messagebox.askyesno(GAME_NAME, prompt):
            return

        ok = self.game.undo(steps)
        if not ok:
            self.status_var.set("悔棋失敗。")
            messagebox.showerror(GAME_NAME, "悔棋失敗。")
            return

        self.game.undo_used += 1
        self.status_var.set("已悔棋。" if steps == 1 else "已悔棋，回退玩家與電腦各一步。")
        self.refresh()

    def pass_turn(self):
        if self.animating or self.game.game_over:
            return
        if self.game.ai_enabled and self.game.current_player == 2:
            return

        self.game.pass_turn()
        self.status_var.set(self.game.status)
        self.refresh()

        if self.game.game_over:
            messagebox.showinfo(GAME_NAME, self.game.winner_text)
            return

        if self.game.ai_enabled and self.game.current_player == 2:
            self.cancel_ai_job()
            self.ai_job = self.root.after(260, self.run_ai_turn)

    def finish_game(self):
        if self.animating:
            return
        if not self.game.game_over:
            self.game.finish_game()
            self.status_var.set(self.game.winner_text)
            self.refresh()
            messagebox.showinfo(GAME_NAME, self.game.winner_text)

    def refresh(self):
        self.draw_board()

        turn_text = "目前回合：黑子" if self.game.current_player == 1 else "目前回合：白子"
        if self.game.ai_enabled and not self.game.game_over and self.game.current_player == 2:
            turn_text += f"（電腦 {AI_LEVEL_LABELS[self.game.ai_level]}）"
        if self.animating:
            turn_text = "目前回合：棋盤展開中"
        self.turn_label.config(text=turn_text)
        self.undo_var.set(self.undo_status_text())

        self.capture_label.config(
            text=(
                f"提子\n黑子：{self.game.captures[1]}\n"
                f"白子：{self.game.captures[2]}\n"
                f"連續虛手：{self.game.pass_count}\n"
                f"歷史步數：{len(self.game.history)}"
            )
        )

        metrics = self.game.board_metrics()
        self.score_var.set(
            f"即時計分\n黑：{metrics['black_score']:.1f}\n白：{metrics['white_score']:.1f}（含貼目 {KOMI}）"
        )

        undo_enabled = (not self.animating) and bool(self.game.history) and self.undo_remaining() > 0
        self.undo_button.state(["!disabled"] if undo_enabled else ["disabled"])

    def draw_board(self):
        self.canvas.delete("all")
        self.canvas.create_rectangle(0, 0, self.canvas_size, self.canvas_size, fill=WOOD_LIGHT, outline="")

        progress = 1.0 if not self.animating else self.intro_frame / INTRO_FRAMES
        visible_lines = max(1, int(math.ceil(self.game.size * progress)))
        last = MARGIN + CELL_SIZE * (self.game.size - 1)

        for index in range(visible_lines):
            offset = MARGIN + index * CELL_SIZE
            self.canvas.create_line(MARGIN, offset, last, offset, fill=LINE_COLOR, width=2)
            self.canvas.create_line(offset, MARGIN, offset, last, fill=LINE_COLOR, width=2)

        stars = STAR_POINTS.get(self.game.size, [])
        for row in stars:
            for col in stars:
                if row < visible_lines and col < visible_lines:
                    x, y = self.grid_to_pixel(row, col)
                    self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=STAR_COLOR, outline="")

        if self.animating:
            sweep_x = MARGIN + int((last - MARGIN) * progress)
            self.canvas.create_rectangle(MARGIN, MARGIN, sweep_x, last, outline="", fill=SWEEP_COLOR, stipple="gray25")

        if self.game.last_move is not None and not self.animating:
            row, col = self.game.last_move
            x, y = self.grid_to_pixel(row, col)
            self.canvas.create_oval(x - 12, y - 12, x + 12, y + 12, outline=HIGHLIGHT_COLOR, width=2)

        radius = CELL_SIZE * STONE_RATIO
        for row in range(self.game.size):
            for col in range(self.game.size):
                stone = self.game.board[row][col]
                if stone == 0:
                    continue
                x, y = self.grid_to_pixel(row, col)
                fill = BLACK_COLOR if stone == 1 else WHITE_COLOR
                outline = "#000000" if stone == 1 else "#7c7c7c"
                self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=fill, outline=outline, width=2)
                if self.game.last_move == (row, col) and not self.animating:
                    mark_fill = "#f4f2de" if stone == 1 else "#b3472f"
                    self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=mark_fill, outline="")

    def grid_to_pixel(self, row, col):
        return MARGIN + col * CELL_SIZE, MARGIN + row * CELL_SIZE

    def pixel_to_grid(self, x, y):
        col = round((x - MARGIN) / CELL_SIZE)
        row = round((y - MARGIN) / CELL_SIZE)
        if not self.game.in_bounds(row, col):
            return None
        px, py = self.grid_to_pixel(row, col)
        if abs(px - x) <= CELL_SIZE / 2 and abs(py - y) <= CELL_SIZE / 2:
            return row, col
        return None

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    GoApp().run()
