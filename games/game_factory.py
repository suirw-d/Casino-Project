import random

from games.card_game import CardGame
from games.deck import Deck
from games.roulette_game import RouletteGame


def build_games(rng: random.Random) -> dict:
    """Створює ігри казино. Єдиний генератор випадкових чисел передається в усі ігри."""
    def deck_factory(is_blackjack: bool) -> Deck:
        return Deck(is_blackjack, rng)

    return {
        "21": CardGame("Гра 21", is_blackjack=False, deck_factory=deck_factory),
        "bj": CardGame("Блекджек", is_blackjack=True, deck_factory=deck_factory),
        "roulette": RouletteGame(rng),
    }
