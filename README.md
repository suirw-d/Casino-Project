# Casino Project

A simple casino simulator that allows users to play different casino games and simulate game outcomes.

## Features

- **Blackjack** – Play the classic card game against the dealer.
- **21** – Play a card game where the goal is to reach 21 points without exceeding it.
- **Game Simulation** – Simulate casino games and observe their outcomes.
- **Roulette** – Place bets and spin the roulette wheel.

## Запуск (введення/виведення через файли)

Програма не читає з консолі й не виводить у консоль: усі відповіді гравця беруться з файлу, а весь хід гри записується в інший файл.

```
python main.py [input.txt] [output.txt]
```

Якщо імена файлів не вказані, використовуються `input.txt` та `output.txt`.

### Формат `input.txt`

- Рядки, що починаються з `@`, — налаштування: `@name=...`, `@balance=...`, `@seed=...` (seed робить гру відтворюваною).
- Решта непорожніх рядків — відповіді гравця, програма читає їх по черзі у порядку запитань (вибір у меню, ставка, «добрати/пас» тощо).
- Усе після `#` — коментар.
- Якщо файл закінчився раніше за гру, сесія завершується автоматично, а в `output.txt` записується підсумок.

Приклад — у файлі `input.txt` у корені проєкту.

### Тести

```
python -m unittest
```

## Веб-версія (клієнт HTML + JavaScript і сервер Python)

Браузер відправляє запит на сервер, сервер обробляє його логікою казино (ті самі класи ігор) і повертає JSON, який JavaScript показує на сторінці. Додатково нічого встановлювати не треба, лише Python.

```
python server.py            # далі відкрити http://localhost:8000
python server.py 9000       # інший порт
```

| Метод і шлях | Тіло запиту (JSON) | Що робить |
|---|---|---|
| `GET /api/state?session=<id>` | — | повертає баланс гравця |
| `POST /api/play` | `{session, game: "21"\|"bj"\|"roulette", bet, action: "hit"\|"stand"` або `choice: "red"\|"black"\|"zero"}` | одна гра, повертає результат, баланс і текст гри |
| `POST /api/simulate` | `{session, bet, rounds}` | симуляція ігор у «21» |
| `POST /api/reset` | `{session}` | скидає баланс |

Файли: `server.py` (HTTP), `web_service.py` (обробка запитів), `web/index.html`, `web/app.js`, `web/style.css` (клієнт).
Помилки запиту (неправильна ставка, невідома гра тощо) повертаються як `{"ok": false, "error": "..."}` з кодом 400.

## About

This project was created as an university assignment as well as just to practice programming skills and to explore how to use github in a team.
