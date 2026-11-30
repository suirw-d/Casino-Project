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
Команду запускати з кореня проєкту: тести лежать у папці `tests/` і імпортують модулі як пакети (`from games.hand import Hand`).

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
| `POST /api/deal` | `{session, game: "21"\|"bj", bet}` | роздача карт: списує ставку й повертає карти гравця (дилера ще не видно) |
| `POST /api/move` | `{session, action: "hit"\|"stand"}` | хід гравця після роздачі, повертає результат і баланс |
| `POST /api/simulate` | `{session, bet, rounds}` | симуляція ігор у «21» |
| `POST /api/reset` | `{session}` | скидає баланс |

Файли: `server.py` (HTTP), `web/service.py` (обробка запитів), `web/static/` — `index.html`, `app.js`, `style.css` (клієнт).
Помилки запиту (неправильна ставка, невідома гра тощо) повертаються як `{"ok": false, "error": "..."}` з кодом 400.
Поки роздача не завершена, інші ігри для цієї сесії повертають код 409.

Сторінка (кнопки «Добрати карту» / «Пас») грає в 21 і Блекджек у два запити: `deal`, а потім `move`, щоб гравець бачив свої карти перед рішенням. Щоб карти в обох запитах були ті самі, сервер запам'ятовує seed колоди роздачі. `/api/play` з полем `action` лишився для гри одним запитом.
Сторінка звертається до того самого адреса й порту, з якого її відкрито, тому працює і `python server.py 9000`.

## Структура проєкту

```
Casino-Project/
├── main.py              # запуск: файловий режим і --console
├── server.py            # запуск: веб-сервер (http://localhost:8000)
├── input.txt            # приклад відповідей гравця для файлового режиму
├── README.md
├── .gitignore
├── core/                # ядро: базові абстракції та керування казино
│   ├── interfaces.py    #   інтерфейси IInputSource, IOutputSink
│   ├── game.py          #   абстрактний клас Game
│   └── casino.py        #   клас Casino: меню, баланс, ставки, підсумок
├── games/               # ігри та їхні складові
│   ├── card.py, deck.py, hand.py
│   ├── card_game.py     #   21 і Блекджек
│   ├── roulette_game.py
│   └── game_factory.py  #   build_games(): створює набір ігор
├── gameio/              # введення/виведення
│   └── file_io.py       #   FileInput, FileWriter, ConsoleInput, ConsoleWriter, GameIO
├── web/                 # веб-версія
│   ├── service.py       #   обробка веб-запитів (CasinoService)
│   └── static/          #   клієнт: index.html, app.js, style.css
└── tests/               # юніт-тести та заглушки
    ├── fakes.py
    └── test_*.py
```

Залежності між пакетами йдуть в один бік: `games` і `gameio` спираються на `core`, а `web`, `main.py` і `server.py` збирають усе разом.

## About

This project was created as an university assignment as well as just to practice programming skills and to explore how to use github in a team.
