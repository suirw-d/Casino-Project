"""Логіка обробки веб-запитів: перетворює запит клієнта на гру казино й повертає результат.

Ігри не переписувалися: запит гравця перетворюється на ті самі «відповіді»,
які раніше читалися з консолі або з файлу, і виконується справжній Casino.menu().
Увесь текст гри збирається в список рядків і повертається клієнту як JSON.
"""
import logging
import random
import threading
from typing import Dict, List, Optional

from casino import Casino
from file_io import GameIO, InputExhaustedError
from game_factory import build_games
from interfaces import IInputSource, IOutputSink

logger = logging.getLogger(__name__)

INITIAL_BALANCE = 500
MAX_ROUNDS = 1000
CARD_GAMES = {"21": "1", "bj": "2"}        # ключ гри -> пункт меню
ROULETTE_CHOICES = {"red": "1", "black": "2", "zero": "3"}


class AnswerList(IInputSource):
    """Джерело введення: віддає по черзі відповіді, зібрані з запиту клієнта."""

    def __init__(self, answers: List[str]):
        self._answers = list(answers)

    def read(self, prompt: str = "") -> str:
        if not self._answers:
            raise InputExhaustedError("Відповіді закінчилися")
        return self._answers.pop(0)


class LineCollector(IOutputSink):
    """Приймач виведення: збирає все, що «каже» гра, у список рядків."""

    def __init__(self):
        self.lines: List[str] = []

    def write(self, text: str = "") -> None:
        self.lines.append(text)


class ApiError(Exception):
    """Помилка у запиті клієнта: перетворюється на HTTP-відповідь із кодом status."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class CasinoService:
    """Зберігає баланс кожного гравця (за id сесії) і обробляє його запити."""

    def __init__(self, rng: Optional[random.Random] = None, initial_balance: int = INITIAL_BALANCE):
        self._rng = rng if rng is not None else random.Random()
        self._initial_balance = initial_balance
        self._balances: Dict[str, int] = {}
        self._lock = threading.Lock()

    # ---------- публічні операції (їх викликає сервер) ----------

    def state(self, session: str) -> dict:
        with self._lock:
            return {"ok": True, "balance": self._balance(session)}

    def reset(self, session: str) -> dict:
        with self._lock:
            self._balances[self._session_id(session)] = self._initial_balance
            logger.info("Сесію '%s' скинуто", session)
            return {"ok": True, "balance": self._initial_balance}

    def play(self, request: dict) -> dict:
        """Одна гра: {session, game: '21'|'bj'|'roulette', bet, action?, choice?}."""
        game = request.get("game")
        with self._lock:
            session = self._session_id(request.get("session"))
            balance = self._balance(session)
            bet = self._check_bet(request.get("bet"), balance)

            if game in CARD_GAMES:
                action = request.get("action")
                if action not in ("hit", "stand"):
                    raise ApiError("Поле 'action' має бути 'hit' або 'stand'.")
                answers = [CARD_GAMES[game], str(bet), "1" if action == "hit" else "0"]
            elif game == "roulette":
                choice = request.get("choice")
                if choice not in ROULETTE_CHOICES:
                    raise ApiError("Поле 'choice' має бути 'red', 'black' або 'zero'.")
                answers = ["3", str(bet), ROULETTE_CHOICES[choice]]
            else:
                raise ApiError(f"Невідома гра: {game!r}. Доступні: 21, bj, roulette.")

            new_balance, log = self._run(balance, answers)
            self._balances[session] = new_balance
            payout = new_balance - balance + bet
            outcome = "win" if payout > bet else ("draw" if payout == bet else "lose")
            logger.info("Гра '%s': сесія %s, ставка $%s, виплата $%s, баланс $%s",
                        game, session, bet, payout, new_balance)
            return {"ok": True, "game": game, "bet": bet, "payout": payout, "outcome": outcome,
                    "balance": new_balance, "log": log}

    def simulate(self, request: dict) -> dict:
        """Симуляція швидких ігор у «21»: {session, bet, rounds}."""
        with self._lock:
            session = self._session_id(request.get("session"))
            balance = self._balance(session)
            bet = self._check_bet(request.get("bet"), balance)
            rounds = self._check_rounds(request.get("rounds"))

            new_balance, log = self._run(balance, ["4", str(bet), str(rounds)])
            self._balances[session] = new_balance
            logger.info("Симуляція: сесія %s, ставка $%s, раундів %s, баланс $%s",
                        session, bet, rounds, new_balance)
            return {"ok": True, "bet": bet, "rounds": rounds, "profit": new_balance - balance,
                    "balance": new_balance, "log": log}

    # ---------- допоміжне ----------

    def _run(self, balance: int, answers: List[str]) -> tuple:
        """Виконує справжнє меню казино з готовими відповідями. Повертає (новий баланс, рядки гри)."""
        writer = LineCollector()
        casino = Casino(GameIO(AnswerList(answers + ["0"]), writer, echo=False),
                        build_games(self._rng), initial_balance=balance)
        casino.menu()
        return casino.balance, self._game_lines(writer.lines)

    @staticmethod
    def _game_lines(lines: List[str]) -> List[str]:
        """Прибирає службовий вивід меню та підсумок сесії, лишає тільки хід гри."""
        result = []
        for line in lines:
            if line.startswith("Дякуємо за гру"):
                break
            if line.startswith("\n=== КАЗИНО") or line.startswith("1. Зіграти"):
                continue
            result.extend(part for part in line.split("\n") if part.strip())
        return result

    def _session_id(self, session) -> str:
        if not isinstance(session, str) or not (0 < len(session) <= 64):
            raise ApiError("Поле 'session' має бути непорожнім рядком (до 64 символів).")
        return session

    def _balance(self, session: str) -> int:
        session = self._session_id(session)
        return self._balances.setdefault(session, self._initial_balance)

    @staticmethod
    def _check_bet(value, balance: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ApiError("Ставка має бути цілим числом.")
        if balance <= 0:
            raise ApiError("Немає коштів для гри. Скиньте баланс.")
        if value <= 0 or value > balance:
            raise ApiError(f"Ставка має бути від 1 до {balance}.")
        return value

    @staticmethod
    def _check_rounds(value) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= MAX_ROUNDS):
            raise ApiError(f"Кількість ігор має бути цілим числом від 1 до {MAX_ROUNDS}.")
        return value
