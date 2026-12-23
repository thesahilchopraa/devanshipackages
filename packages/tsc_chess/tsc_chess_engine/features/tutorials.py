"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Dedicated Learning Center containing all 23 structured chess lessons
(Introduction to Endgames), each with interactive practice FENs,
step-by-step instructions, target moves, and mini-quizzes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import chess


@dataclass(frozen=True)
class Lesson:
    lesson_id: int
    title: str
    category: str
    summary: str
    instructions: list[str]
    practice_fen: str
    expected_uci: str
    quiz_question: str
    quiz_options: list[str]
    quiz_correct_index: int


LESSONS: list[Lesson] = [
    Lesson(
        1, "Introduction to Chess", "Basics",
        "Chess is a strategy game played on an 8x8 board where the goal is to checkmate the opponent's king.",
        ["White always moves first.", "Each player starts with 16 pieces: 1 King, 1 Queen, 2 Rooks, 2 Bishops, 2 Knights, and 8 Pawns.", "Practice: Open the game by pushing the White king's pawn from e2 to e4."],
        chess.STARTING_FEN, "e2e4",
        "Which side always makes the first move in chess?",
        ["White", "Black", "Whoever wins a coin flip"], 0,
    ),
    Lesson(
        2, "Chessboard Coordinates", "Basics",
        "Files are columns labeled a–h; ranks are rows numbered 1–8.",
        ["Every square has a unique name like e4 or g1.", "The center squares are d4, e4, d5, and e5.", "Practice: Move the White pawn from d2 to d4."],
        chess.STARTING_FEN, "d2d4",
        "What are the four central squares of a chessboard?",
        ["a1, a8, h1, h8", "d4, e4, d5, e5", "c3, c6, f3, f6"], 1,
    ),
    Lesson(
        3, "How the King Moves", "Piece Movement",
        "The King moves 1 square in any direction and must never move into check.",
        ["The King is the most important piece.", "It can step horizontally, vertically, or diagonally by 1 square.", "Practice: Move the White King from e1 to e2."],
        "4k3/8/8/8/8/8/8/4K3 w - - 0 1", "e1e2",
        "How many squares can a King normally move in one turn?",
        ["1 square in any direction", "2 squares forward", "Any number of squares"], 0,
    ),
    Lesson(
        4, "How the Queen Moves", "Piece Movement",
        "The Queen combines the power of a Rook and a Bishop.",
        ["Moves any number of clear squares horizontally, vertically, or diagonally.", "Cannot jump over other pieces.", "Practice: Move the Queen from d1 to h5."],
        "4k3/8/8/8/8/8/8/3QK3 w - - 0 1", "d1h5",
        "What is the approximate point value of a Queen?",
        ["3 points", "5 points", "9 points"], 2,
    ),
    Lesson(
        5, "How the Rook Moves", "Piece Movement",
        "The Rook is a major piece worth 5 points that dominates open files and ranks.",
        ["Moves horizontally or vertically any number of unobstructed squares.", "Cannot jump over pieces.", "Practice: Move the Rook from a1 to a8."],
        "4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8",
        "In which directions can a Rook move?",
        ["Diagonally only", "Horizontally and vertically", "In an L-shape"], 1,
    ),
    Lesson(
        6, "How the Bishop Moves", "Piece Movement",
        "Each Bishop moves diagonally and stays on one square color for the entire game.",
        ["Moves any number of unobstructed diagonal squares.", "A light-squared bishop can never reach dark squares.", "Practice: Move the Bishop from c1 to h6."],
        "4k3/8/8/8/8/8/8/2B1K3 w - - 0 1", "c1h6",
        "Can a light-squared Bishop ever land on a dark square?",
        ["Yes, after capturing", "No, never", "Only in the endgame"], 1,
    ),
    Lesson(
        7, "How the Knight Moves", "Piece Movement",
        "The Knight moves in an L-shape and is the only piece that can jump over other pieces.",
        ["Moves 2 squares in one direction and 1 square perpendicular.", "Every move changes the color of the square the Knight stands on.", "Practice: Jump the Knight from g1 to f3."],
        chess.STARTING_FEN, "g1f3",
        "Which piece is allowed to jump over other pieces?",
        ["Rook", "Bishop", "Knight"], 2,
    ),
    Lesson(
        8, "How Pawns Move", "Piece Movement",
        "Pawns advance forward 1 square (or 2 from their starting rank) and capture diagonally.",
        ["Pawns can never move backward.", "If blocked directly in front, a pawn cannot push forward.", "Practice: Push the pawn from c2 to c4."],
        "4k3/8/8/8/8/8/2P5/4K3 w - - 0 1", "c2c4",
        "When can a pawn move two squares forward?",
        ["On any turn", "Only on its very first move from its starting rank", "Only when capturing"], 1,
    ),
    Lesson(
        9, "Capturing Pieces", "Core Rules",
        "Capture an opponent's piece by landing on its square with a legal move.",
        ["Captured pieces are removed from the board.", "Look for undefended opponent pieces.", "Practice: Capture the Black pawn on d5 with your White pawn on e4."],
        "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5",
        "How do pawns capture opponent pieces?",
        ["Straight ahead", "One square diagonally forward", "Backwards"], 1,
    ),
    Lesson(
        10, "Check", "Core Rules",
        "When a King is under direct attack, it is in Check and must respond immediately.",
        ["Three ways to escape check: Move the King, Block the attack, or Capture the attacker.", "Practice: Deliver check with the White Rook from a1 to e1."],
        "4k3/8/8/8/8/8/8/R5K1 w - - 0 1", "a1e1",
        "What are the three legal ways to get out of check?",
        ["Move, Block, or Capture", "Castle, Promote, or Resign", "Skip your turn"], 0,
    ),
    Lesson(
        11, "Checkmate", "Core Rules",
        "Checkmate occurs when a King is in check and has no legal way to escape.",
        ["Checkmate ends the game immediately.", "Practice: Deliver Back-Rank Checkmate by moving the Rook from d1 to d8."],
        "6k1/5ppp/8/8/8/8/8/3R2K1 w - - 0 1", "d1d8",
        "What happens immediately after checkmate?",
        ["The opponent gets one more move", "The game ends and the attacking player wins", "The game is a draw"], 1,
    ),
    Lesson(
        12, "Stalemate", "Core Rules",
        "Stalemate happens when the player to move is NOT in check but has no legal moves.",
        ["Stalemate is always a Draw (1/2-1/2).", "When winning, be careful not to trap the opponent's King without giving check!", "Practice: Give checkmate with Queen to g7 instead of stalemating."],
        "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1", "f7g7",
        "What is the result of a stalemate?",
        ["White wins", "Black wins", "A Draw"], 2,
    ),
    Lesson(
        13, "Castling", "Special Rules",
        "Castling moves the King two squares toward a Rook and jumps the Rook over to the other side.",
        ["Neither the King nor Rook may have moved previously.", "No pieces may stand between them, and the King cannot castle out of, through, or into check.", "Practice: Castle kingside by moving the King from e1 to g1."],
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1",
        "Can you castle while your King is currently in check?",
        ["Yes", "No, never", "Only queenside"], 1,
    ),
    Lesson(
        14, "En Passant", "Special Rules",
        "A special pawn capture available immediately after an opponent's pawn advances two squares past yours.",
        ["Must be played on the very next turn or the right is lost.", "Practice: Capture en passant by moving your pawn from e5 to d6."],
        "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6",
        "When must an en passant capture be made?",
        ["Anytime later in the game", "Immediately on the very next turn", "Only by a Rook"], 1,
    ),
    Lesson(
        15, "Pawn Promotion", "Special Rules",
        "When a pawn reaches the opponent's back rank, it immediately transforms into a Queen, Rook, Bishop, or Knight.",
        ["Usually you choose a Queen, the strongest piece.", "Practice: Advance the pawn from e7 to e8 and promote to a Queen."],
        "7k/4P3/8/8/8/8/8/4K3 w - - 0 1", "e7e8q",
        "Which piece can a pawn NOT promote into?",
        ["Queen", "Knight", "King"], 2,
    ),
    Lesson(
        16, "Basic Openings", "Strategy",
        "Good openings follow three principles: control the center, develop knights and bishops, and castle early.",
        ["Avoid moving the same piece repeatedly in the opening.", "Practice: Develop your bishop to c4 targeting the f7 square."],
        "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f1c4",
        "Which is a core opening principle?",
        ["Move only edge pawns", "Control the center and develop pieces", "Bring the King to the center"], 1,
    ),
    Lesson(
        17, "Basic Tactics", "Tactics",
        "Tactics are short forced sequences that win material or deliver checkmate.",
        ["Always look for Checks, Captures, and Threats.", "Practice: Capture the undefended Black Knight on f6 with your Queen."],
        "4k3/8/5n2/8/8/8/5Q2/4K3 w - - 0 1", "f2f6",
        "What is the best checklist for spotting tactics?",
        ["Checks, Captures, and Threats", "Only quiet pawn moves", "Moving backward"], 0,
    ),
    Lesson(
        18, "Forks", "Tactics",
        "A fork is a single move that attacks two or more opponent pieces simultaneously.",
        ["Knights are famous for Royal Forks (attacking King and Queen at once).", "Practice: Fork the Black King and Rook by jumping the Knight from e5 to f7."],
        "4k2r/8/8/4N3/8/8/8/4K3 w - - 0 1", "e5f7",
        "What does a 'fork' accomplish?",
        ["Defends one piece", "Attacks two or more targets at the same time", "Trades Kings"], 1,
    ),
    Lesson(
        19, "Pins", "Tactics",
        "A pin immobilizes an opponent piece because moving it would expose a more valuable piece behind it.",
        ["An absolute pin is against the King—moving the pinned piece is illegal.", "Practice: Pin the Black Knight on c6 to the King on e8 with Bb5."],
        "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5",
        "Which pieces can create a pin?",
        ["Long-range pieces (Queen, Rook, Bishop)", "Knights and Pawns", "Only Kings"], 0,
    ),
    Lesson(
        20, "Skewers", "Tactics",
        "A skewer is the reverse of a pin: you attack a valuable piece, forcing it to move and exposing a piece behind it.",
        ["Attack the King to force it aside and win the Rook behind it.", "Practice: Skewer the King and Rook with Ra1 to a8."],
        "4k2r/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8",
        "How does a skewer differ from a pin?",
        ["The more valuable piece is in front in a skewer", "Skewers only use Knights", "They are identical"], 0,
    ),
    Lesson(
        21, "Discovered Attacks", "Tactics",
        "Moving one piece uncovers an attack from a long-range piece sitting behind it.",
        ["Discovered checks are especially powerful because the moving piece can capture freely.", "Practice: Move the Bishop from e4 to h7+ to uncover a Rook attack."],
        "4k3/8/8/8/4B3/8/8/4R1K1 w - - 0 1", "e4h7",
        "Why are discovered checks so dangerous?",
        ["The opponent must answer the check while your moving piece attacks elsewhere", "They allow two moves in a row", "They remove castling"], 0,
    ),
    Lesson(
        22, "Double Attacks", "Tactics",
        "A double attack threatens two distinct objectives at once (e.g., checkmate and a loose piece).",
        ["Queens excel at creating double attacks across files and diagonals.", "Practice: Play Qd5 to attack both the King on e8 (via checkmate threat) and the Rook on a8."],
        "r3k3/8/8/8/8/8/3Q4/4K3 w - - 0 1", "d2d5",
        "Why is a double attack effective?",
        ["Your opponent can usually only defend one threat per turn", "It forces a draw", "It skips the opponent's turn"], 0,
    ),
    Lesson(
        23, "Endgame Basics", "Endgames",
        "In the endgame, activate your King and push passed pawns toward promotion.",
        ["An active King is a strong fighting piece once Queens are off the board.", "Practice: Support your pawn by marching the King from e5 to f6."],
        "8/5k2/8/4KP2/8/8/8/8 w - - 0 1", "e5f6",
        "What is a key rule of chess endgames?",
        ["Hide the King in the corner forever", "Activate your King and push passed pawns", "Never promote pawns"], 1,
    ),
]


class TutorialManager:
    """Provides structured access to all 23 Learning Center lessons."""

    def __init__(self) -> None:
        self._lessons_by_id: dict[int, Lesson] = {l.lesson_id: l for l in LESSONS}

    def get_all_lessons(self) -> list[Lesson]:
        return list(LESSONS)

    def get_lesson(self, lesson_id: int) -> Optional[Lesson]:
        return self._lessons_by_id.get(lesson_id)

    @staticmethod
    def verify_practice_move(lesson: Lesson, uci_move: str) -> bool:
        """Verify that the user's move is legal in the lesson FEN and matches the goal."""
        board = chess.Board(lesson.practice_fen)
        try:
            mv = chess.Move.from_uci(uci_move.strip())
        except ValueError:
            return False
        if mv not in board.legal_moves:
            return False
        return mv.uci() == lesson.expected_uci