import json
import random
import threading
import unittest
import urllib.error
import urllib.request

import server
from web.service import ApiError, CasinoService


class TestCasinoService(unittest.TestCase):
    def setUp(self):
        self.service = CasinoService(random.Random(1))

    def test_new_session_starts_with_default_balance(self):
        self.assertEqual(self.service.state("a")["balance"], 500)

    def test_balances_are_separate_per_session(self):
        self.service.play({"session": "a", "game": "roulette", "bet": 100, "choice": "red"})
        self.assertEqual(self.service.state("b")["balance"], 500)

    def test_roulette_result_is_consistent(self):
        result = self.service.play({"session": "a", "game": "roulette", "bet": 50, "choice": "black"})
        self.assertIn(result["outcome"], ("win", "lose"))
        self.assertEqual(result["balance"], 500 - 50 + result["payout"])
        self.assertTrue(any("Кулька зупинилася" in line for line in result["log"]))

    def test_card_game_plays_exactly_one_round(self):
        for game in ("21", "bj"):
            result = self.service.play({"session": game, "game": game, "bet": 10, "action": "hit"})
            self.assertEqual(sum(1 for line in result["log"] if line.startswith("--- ")), 1)
            self.assertEqual(result["balance"], 500 - 10 + result["payout"])

    def test_log_has_no_menu_or_summary(self):
        result = self.service.play({"session": "a", "game": "21", "bet": 10, "action": "stand"})
        text = "\n".join(result["log"])
        self.assertNotIn("КАЗИНО", text)
        self.assertNotIn("ПІДСУМОК СЕСІЇ", text)

    def test_outcome_matches_payout(self):
        for index in range(30):
            result = self.service.play({"session": f"s{index}", "game": "21", "bet": 10, "action": "stand"})
            expected = "win" if result["payout"] > 10 else ("draw" if result["payout"] == 10 else "lose")
            self.assertEqual(result["outcome"], expected)

    def test_simulation_updates_balance(self):
        result = self.service.simulate({"session": "a", "bet": 10, "rounds": 20})
        self.assertEqual(result["rounds"], 20)
        self.assertEqual(result["balance"], 500 + result["profit"])
        self.assertTrue(any("РЕЗУЛЬТАТИ СИМУЛЯЦІЇ" in line for line in result["log"]))

    def test_reset_restores_balance(self):
        self.service.play({"session": "a", "game": "roulette", "bet": 500, "choice": "zero"})
        self.assertEqual(self.service.reset("a")["balance"], 500)

    def test_same_seed_gives_same_result(self):
        first = CasinoService(random.Random(7)).play(
            {"session": "a", "game": "bj", "bet": 20, "action": "hit"})
        second = CasinoService(random.Random(7)).play(
            {"session": "a", "game": "bj", "bet": 20, "action": "hit"})
        self.assertEqual(first, second)

    def test_invalid_requests_are_rejected(self):
        bad = [
            {"session": "a", "game": "poker", "bet": 10},
            {"session": "a", "game": "21", "bet": 10},                          # немає action
            {"session": "a", "game": "21", "bet": 10, "action": "fold"},
            {"session": "a", "game": "roulette", "bet": 10, "choice": "blue"},
            {"session": "a", "game": "21", "bet": 0, "action": "hit"},
            {"session": "a", "game": "21", "bet": -5, "action": "hit"},
            {"session": "a", "game": "21", "bet": 501, "action": "hit"},        # більше за баланс
            {"session": "a", "game": "21", "bet": "10", "action": "hit"},       # рядок замість числа
            {"session": "a", "game": "21", "bet": True, "action": "hit"},
            {"game": "21", "bet": 10, "action": "hit"},                         # без session
        ]
        for request in bad:
            with self.subTest(request=request):
                with self.assertRaises(ApiError):
                    self.service.play(request)
        self.assertEqual(self.service.state("a")["balance"], 500)

    def test_invalid_rounds_are_rejected(self):
        for rounds in (0, -1, 1001, "5", None, 2.5):
            with self.subTest(rounds=rounds):
                with self.assertRaises(ApiError):
                    self.service.simulate({"session": "a", "bet": 10, "rounds": rounds})

    def test_cannot_play_with_zero_balance(self):
        service = CasinoService(random.Random(1), initial_balance=0)
        with self.assertRaises(ApiError):
            service.play({"session": "a", "game": "21", "bet": 1, "action": "hit"})


def card_line(log, prefix):
    """Рядок з картами ('Ваші карти: ...' або 'Карти дилера: ...') без суми."""
    return next(line for line in log if line.startswith(prefix)).split(" | ")[0]


class TestTwoStepCards(unittest.TestCase):
    """Карткова гра у два запити: deal (роздача) -> move (добрати / пас)."""

    def setUp(self):
        self.service = CasinoService(random.Random(11))

    def deal(self, game="bj", bet=50, session="a"):
        return self.service.deal({"session": session, "game": game, "bet": bet})

    def test_deal_shows_player_cards_and_hides_dealer(self):
        result = self.deal()
        self.assertFalse(result["finished"])
        self.assertTrue(any(line.startswith("Ваші карти") for line in result["log"]))
        self.assertFalse(any(line.startswith("Карти дилера") for line in result["log"]))
        self.assertNotIn("outcome", result)

    def test_bet_is_taken_on_deal(self):
        self.assertEqual(self.deal(bet=50)["balance"], 450)
        self.assertEqual(self.service.state("a")["balance"], 450)

    def test_move_continues_with_the_same_cards(self):
        for game in ("21", "bj"):
            for action in ("hit", "stand"):
                with self.subTest(game=game, action=action):
                    session = game + action
                    dealt = self.deal(game=game, session=session)
                    result = self.service.move({"session": session, "action": action})
                    self.assertTrue(result["finished"])
                    first_hand = card_line(dealt["log"], "Ваші карти")
                    self.assertEqual(card_line(result["log"], "Ваші карти"), first_hand)

    def test_hit_adds_exactly_one_card(self):
        self.deal()
        result = self.service.move({"session": "a", "action": "hit"})
        hands = [line for line in result["log"] if line.startswith("Ваші карти")]
        self.assertEqual(len(hands), 2)
        self.assertEqual(hands[1].count("'"), hands[0].count("'") + 2)   # на одну карту більше

    def test_result_and_balance_are_consistent(self):
        self.deal(bet=40)
        result = self.service.move({"session": "a", "action": "stand"})
        self.assertEqual(result["balance"], 500 - 40 + result["payout"])
        expected = "win" if result["payout"] > 40 else ("draw" if result["payout"] == 40 else "lose")
        self.assertEqual(result["outcome"], expected)
        self.assertIsNone(self.service.state("a")["round"])

    def test_state_returns_unfinished_round(self):
        dealt = self.deal(game="21", bet=30)
        state = self.service.state("a")
        self.assertEqual(state["round"]["game"], "21")
        self.assertEqual(state["round"]["log"], dealt["log"])

    def test_other_actions_are_blocked_during_round(self):
        self.deal()
        for call in (lambda: self.deal(),
                     lambda: self.service.play({"session": "a", "game": "roulette", "bet": 10, "choice": "red"}),
                     lambda: self.service.simulate({"session": "a", "bet": 10, "rounds": 5})):
            with self.assertRaises(ApiError) as error:
                call()
            self.assertEqual(error.exception.status, 409)

    def test_move_without_deal_is_rejected(self):
        with self.assertRaises(ApiError) as error:
            self.service.move({"session": "a", "action": "hit"})
        self.assertEqual(error.exception.status, 409)

    def test_invalid_deal_and_move_are_rejected(self):
        for request in ({"session": "a", "game": "roulette", "bet": 10},
                        {"session": "a", "game": "bj", "bet": 0},
                        {"session": "a", "game": "bj", "bet": 501}):
            with self.subTest(request=request):
                with self.assertRaises(ApiError):
                    self.service.deal(request)
        self.deal()
        with self.assertRaises(ApiError):
            self.service.move({"session": "a", "action": "fold"})
        self.assertIsNotNone(self.service.state("a")["round"])   # роздача не загубилася

    def test_reset_cancels_round(self):
        self.deal()
        self.service.reset("a")
        self.assertIsNone(self.service.state("a")["round"])
        self.assertEqual(self.service.state("a")["balance"], 500)

    def test_deal_does_not_log_game_error(self):
        with self.assertNoLogs("core.casino", level="ERROR"):
            self.deal()


class TestHttpServer(unittest.TestCase):
    """Справжні HTTP-запити до сервера, піднятого на вільному порту."""

    @classmethod
    def setUpClass(cls):
        server.CasinoHandler.service = CasinoService(random.Random(3))
        cls.httpd = server.make_server(port=0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, path, body=None, raw=None):
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode("utf-8"))
        request = urllib.request.Request(self.base + path, data=data,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def test_index_page_is_served(self):
        status, headers, body = self.call("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("ДОДЕПОВКА", body.decode("utf-8"))

    def test_static_files_are_served(self):
        self.assertEqual(self.call("/static/app.js")[0], 200)
        self.assertEqual(self.call("/static/style.css")[0], 200)

    def test_path_traversal_is_blocked(self):
        self.assertEqual(self.call("/static/../server.py")[0], 404)
        self.assertEqual(self.call("/static/..%2Fserver.py")[0], 404)

    def test_play_returns_json(self):
        status, headers, body = self.call("/api/play", {"session": "h1", "game": "roulette",
                                                        "bet": 10, "choice": "red"})
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertTrue(data["ok"])
        self.assertIn("balance", data)

    def test_state_returns_balance(self):
        status, _, body = self.call("/api/state?session=h2")
        self.assertEqual((status, json.loads(body)["balance"]), (200, 500))

    def test_bad_request_returns_400_with_message(self):
        status, _, body = self.call("/api/play", {"session": "h3", "game": "21", "bet": 9999, "action": "hit"})
        data = json.loads(body)
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])
        self.assertIn("Ставка", data["error"])

    def test_broken_json_returns_400(self):
        self.assertEqual(self.call("/api/play", raw=b"{not json")[0], 400)
        self.assertEqual(self.call("/api/play", raw=b"[1, 2]")[0], 400)

    def test_deal_and_move_over_http(self):
        status, _, body = self.call("/api/deal", {"session": "h4", "game": "21", "bet": 10})
        dealt = json.loads(body)
        self.assertEqual((status, dealt["finished"]), (200, False))
        status, _, body = self.call("/api/move", {"session": "h4", "action": "stand"})
        result = json.loads(body)
        self.assertEqual((status, result["finished"]), (200, True))
        self.assertIn(result["outcome"], ("win", "draw", "lose"))

    def test_move_without_round_returns_409(self):
        status, _, body = self.call("/api/move", {"session": "h5", "action": "hit"})
        self.assertEqual(status, 409)
        self.assertFalse(json.loads(body)["ok"])

    def test_unknown_route_returns_404(self):
        self.assertEqual(self.call("/api/nope")[0], 404)
        self.assertEqual(self.call("/api/nope", {"a": 1})[0], 404)


if __name__ == "__main__":
    unittest.main()
