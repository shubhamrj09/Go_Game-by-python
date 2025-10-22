"""
Go (Baduk) game with Tkinter — Human vs Computer (Heuristic AI)

Features added compared to the previous file:
- Human vs Computer mode; choose color at start (Black/White)
- Heuristic AI (medium): prefers capture moves, then moves increasing liberties, else picks random legal move
- Komi for White (6.5) included in final scoring
- Full scoring shown at game end (stones + simple territory + komi)
- AI turn automation, pass handling, undo, reset

Run: python go_game_tkinter.py

"""

import tkinter as tk
from tkinter import messagebox, simpledialog
import copy
import random

EMPTY = 0
BLACK = 1
WHITE = 2

class GoGame:
    def __init__(self, size=9, komi=6.5):
        self.size = size
        self.komi = komi
        self.board = [[EMPTY]*size for _ in range(size)]
        self.current = BLACK
        self.history = []  # store previous board states for undo
        self.previous_hashes = set()
        self.pass_count = 0

    def copy_board(self):
        return [row[:] for row in self.board]

    def board_hash(self, board=None):
        b = board if board is not None else self.board
        return tuple(tuple(row) for row in b)

    def neighbors(self, r, c):
        for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
            nr, nc = r+dr, c+dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                yield nr, nc

    def group_and_liberties(self, r, c, board=None):
        if board is None:
            board = self.board
        color = board[r][c]
        if color == EMPTY:
            return set(), set()
        stack = [(r,c)]
        group = set()
        liberties = set()
        visited = set()
        while stack:
            x,y = stack.pop()
            if (x,y) in visited:
                continue
            visited.add((x,y))
            group.add((x,y))
            for nr,nc in self.neighbors(x,y):
                if board[nr][nc] == EMPTY:
                    liberties.add((nr,nc))
                elif board[nr][nc] == color and (nr,nc) not in visited:
                    stack.append((nr,nc))
        return group, liberties

    def remove_group(self, group):
        for r,c in group:
            self.board[r][c] = EMPTY

    def legal_move_apply(self, r, c, color, board=None):
        # Returns new candidate board after applying move (or None if illegal)
        if board is None:
            board = [row[:] for row in self.board]
        if board[r][c] != EMPTY:
            return None
        board[r][c] = color
        opponent = BLACK if color == WHITE else WHITE
        # capture opponent groups with no liberties
        to_remove = []
        for nr,nc in self.neighbors(r,c):
            if board[nr][nc] == opponent:
                g, libs = self.group_and_liberties(nr,nc, board)
                if len(libs) == 0:
                    to_remove.extend(g)
        for (rr,cc) in to_remove:
            board[rr][cc] = EMPTY
        # suicide check
        g2, libs2 = self.group_and_liberties(r,c, board)
        if len(libs2) == 0:
            return None
        # ko check against previous hashes is done by caller
        return board

    def play(self, r, c):
        candidate = self.legal_move_apply(r, c, self.current)
        if candidate is None:
            return False, 'Illegal move (occupied, suicide, or invalid)'
        h = tuple(tuple(row) for row in candidate)
        if h in self.previous_hashes:
            return False, 'Ko rule: cannot repeat previous position'
        # commit
        self.history.append(self.copy_board())
        self.board = [list(row) for row in candidate]
        self.previous_hashes.add(self.board_hash(self.board))
        self.pass_count = 0
        self.current = BLACK if self.current == WHITE else WHITE
        return True, 'Played'

    def pass_turn(self):
        self.history.append(self.copy_board())
        self.pass_count += 1
        self.current = BLACK if self.current == WHITE else WHITE
        self.previous_hashes.add(self.board_hash())

    def undo(self):
        if not self.history:
            return False
        self.board = self.history.pop()
        self.previous_hashes = set(tuple(tuple(row) for row in b) for b in self.history)
        self.current = BLACK if self.current == WHITE else WHITE
        return True

    def legal_moves(self, color=None):
        if color is None:
            color = self.current
        moves = []
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] != EMPTY:
                    continue
                candidate = self.legal_move_apply(r, c, color)
                if candidate is None:
                    continue
                h = self.board_hash(candidate)
                if h in self.previous_hashes:
                    continue
                moves.append((r,c,candidate))
        return moves

    def count_territory(self):
        # Simple territory estimator: flood fill empty regions; if bordering only one color -> that color gets territory
        visited = set()
        black_score = 0
        white_score = 0
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == EMPTY and (r,c) not in visited:
                    stack = [(r,c)]
                    region = set()
                    borders = set()
                    while stack:
                        x,y = stack.pop()
                        if (x,y) in region:
                            continue
                        region.add((x,y))
                        for nr,nc in self.neighbors(x,y):
                            if self.board[nr][nc] == EMPTY and (nr,nc) not in region:
                                stack.append((nr,nc))
                            elif self.board[nr][nc] in (BLACK, WHITE):
                                borders.add(self.board[nr][nc])
                    visited |= region
                    if len(borders) == 1:
                        if BLACK in borders:
                            black_score += len(region)
                        else:
                            white_score += len(region)
        # add stones on board too
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == BLACK:
                    black_score += 1
                elif self.board[r][c] == WHITE:
                    white_score += 1
        return black_score, white_score

class HeuristicAI:
    """Simple heuristic AI:
    - Prefer moves that capture the most opponent stones
    - Prefer moves that increase liberties of the placed stone's group
    - Otherwise pick random legal move
    """
    def __init__(self, game, color):
        self.game = game
        self.color = color

    def evaluate_move(self, r, c, candidate_board):
        # score based on captures and liberties
        # captures = difference in opponent stones
        opponent = BLACK if self.color == WHITE else WHITE
        before = sum(row.count(opponent) for row in self.game.board)
        after = sum(row.count(opponent) for row in candidate_board)
        captures = before - after
        # liberties of the placed stone's group
        g, libs = self.game.group_and_liberties(r, c, candidate_board)
        liberties_count = len(libs)
        return captures*10 + liberties_count

    def pick_move(self):
        moves = self.game.legal_moves(self.color)
        if not moves:
            return None
        scored = []
        for r,c,candidate in moves:
            score = self.evaluate_move(r,c,candidate)
            scored.append((score, (r,c)))
        # sort descending by score
        scored.sort(reverse=True, key=lambda x: x[0])
        # take top moves (within best score) and pick random among them to avoid deterministic play
        best_score = scored[0][0]
        best_moves = [m for s,m in scored if s == best_score]
        return random.choice(best_moves)

class GoGUI(tk.Tk):
    def __init__(self, size=9, cell=40, margin=20):
        super().__init__()
        self.title('Go - Human vs Computer')
        self.size = size
        self.cell = cell
        self.margin = margin
        self.game = GoGame(size=size)
        self.human_color = None
        self.ai = None
        self.ai_thinking = False
        w = margin*2 + cell*(size-1)
        h = w
        self.canvas = tk.Canvas(self, width=w, height=h, bg='#DEB887')
        self.canvas.grid(row=0, column=0, columnspan=4)
        self.canvas.bind('<Button-1>', self.click)
        # buttons
        self.info_label = tk.Label(self, text='Choose color to start', font=('Helvetica', 12))
        self.info_label.grid(row=1, column=0)
        self.pass_button = tk.Button(self, text='Pass', command=self.pass_move)
        self.pass_button.grid(row=1, column=1)
        self.undo_button = tk.Button(self, text='Undo', command=self.undo_move)
        self.undo_button.grid(row=1, column=2)
        self.reset_button = tk.Button(self, text='Reset', command=self.reset)
        self.reset_button.grid(row=1, column=3)
        # Start dialog for color selection
        self.after(100, self.choose_color_dialog)
        self.draw_board()

    def choose_color_dialog(self):
        ans = messagebox.askquestion('Choose color', 'Do you want to play Black (play first)?')
        if ans == 'yes':
            self.human_color = BLACK
        else:
            self.human_color = WHITE
        self.ai = HeuristicAI(self.game, BLACK if self.human_color == WHITE else WHITE)
        self.update_info()
        self.draw_board()
        # if human chose White, AI plays Black first
        if self.human_color == WHITE and self.game.current == BLACK:
            self.after(200, self.ai_move)

    def coord_to_point(self, r, c):
        x = self.margin + c*self.cell
        y = self.margin + r*self.cell
        return x, y

    def point_to_coord(self, x, y):
        # find nearest intersection
        c = round((x - self.margin)/self.cell)
        r = round((y - self.margin)/self.cell)
        if 0 <= r < self.size and 0 <= c < self.size:
            return r, c
        return None, None

    def draw_board(self):
        self.canvas.delete('all')
        # grid lines
        for i in range(self.size):
            x0 = self.margin
            x1 = self.margin + self.cell*(self.size-1)
            y = self.margin + i*self.cell
            self.canvas.create_line(x0, y, x1, y)
            self.canvas.create_line(y, x0, y, x1)
        # star points for common sizes
        star_points = []
        if self.size in (9, 13, 19):
            if self.size == 9:
                pts = [(2,2),(2,6),(6,2),(6,6),(4,4)]
            elif self.size == 13:
                pts = [(3,3),(3,9),(9,3),(9,9),(6,6)]
            else:
                pts = [(3,3),(3,9),(3,15),(9,3),(9,9),(9,15),(15,3),(15,9),(15,15)]
            star_points = pts
        for r,c in star_points:
            x,y = self.coord_to_point(r,c)
            self.canvas.create_oval(x-4,y-4,x+4,y+4, fill='black')
        # stones
        for r in range(self.size):
            for c in range(self.size):
                v = self.game.board[r][c]
                if v != EMPTY:
                    x,y = self.coord_to_point(r,c)
                    rsize = self.cell*0.45
                    color = 'black' if v == BLACK else 'white'
                    self.canvas.create_oval(x-rsize, y-rsize, x+rsize, y+rsize, fill=color, outline='black')
        self.update_info()

    def update_info(self):
        who = 'Black' if self.game.current == BLACK else 'White'
        player = 'Human' if self.game.current == self.human_color else 'Computer'
        self.info_label.config(text=f"{who} to play — ({player})")

    def click(self, event):
        if self.ai_thinking:
            return
        r,c = self.point_to_coord(event.x, event.y)
        if r is None:
            return
        # ensure it's human's turn
        if self.game.current != self.human_color:
            messagebox.showinfo('Wait', 'It is not your turn')
            return
        ok,msg = self.game.play(r,c)
        if not ok:
            messagebox.showinfo('Illegal move', msg)
            return
        self.draw_board()
        self.check_end()
        # schedule AI move if game not ended
        if self.game.current != self.human_color:
            self.after(150, self.ai_move)

    def ai_move(self):
        if self.ai is None:
            return
        if self.game.current == self.human_color:
            return
        self.ai_thinking = True
        move = self.ai.pick_move()
        if move is None:
            # pass
            self.game.pass_turn()
            self.ai_thinking = False
            self.draw_board()
            self.check_end()
            return
        r,c = move
        ok,msg = self.game.play(r,c)
        # if move unexpectedly illegal, just pass
        if not ok:
            self.game.pass_turn()
        self.ai_thinking = False
        self.draw_board()
        self.check_end()

    def pass_move(self):
        # only allow human to pass on human's turn
        if self.game.current != self.human_color:
            messagebox.showinfo('Wait', 'It is not your turn')
            return
        self.game.pass_turn()
        self.draw_board()
        self.check_end()
        if self.game.current != self.human_color:
            self.after(150, self.ai_move)

    def undo_move(self):
        ok = self.game.undo()
        if not ok:
            messagebox.showinfo('Undo', 'Nothing to undo')
        self.draw_board()

    def reset(self):
        self.game = GoGame(size=self.size)
        self.human_color = None
        self.ai = None
        self.ai_thinking = False
        self.info_label.config(text='Choose color to start')
        self.after(100, self.choose_color_dialog)
        self.draw_board()

    def check_end(self):
        if self.game.pass_count >= 2:
            b, w = self.game.count_territory()
            # apply komi to white's score
            w_final = w + self.game.komi
            # determine winner
            if b > w_final:
                winner = f'Black wins by {b - w_final:.1f} points'
            else:
                winner = f'White wins by {w_final - b:.1f} points'
            msg = f'Game over.\nBlack: {b}  White: {w}  (White komi: {self.game.komi})\n\nFinal: {winner}'
            messagebox.showinfo('Result', msg)

if __name__ == '__main__':
    import sys
    size = 9
    if len(sys.argv) > 1:
        try:
            size = int(sys.argv[1])
            if size < 5 or size > 19:
                size = 9
        except:
            size = 9
    app = GoGUI(size=size)
    app.mainloop()