// Клієнтська частина: збирає дані з форми, відправляє запит на сервер (fetch)
// і показує відповідь. Усю логіку гри виконує сервер (Python).

"use strict";

const $ = (id) => document.getElementById(id);

// Сторінку зазвичай віддає сам server.py — тоді запити йдуть на ту саму адресу й порт,
// з яких її відкрито (працює і для «python server.py 9000»).
// Якщо index.html відкрито просто як файл (file://), звертаємось до server.py на порту за замовчуванням.
const API_BASE = location.protocol === "file:" ? "http://localhost:8000" : "";

// Ідентифікатор гравця: сервер за ним пам'ятає баланс
function getSession() {
    try {
        let id = localStorage.getItem("casino-session");
        if (!id) {
            id = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
            localStorage.setItem("casino-session", id);
        }
        return id;
    } catch (e) {
        return "anonymous-" + (window.__fallbackId ||= String(Date.now()));
    }
}
const SESSION = getSession();

// ---------- запити до сервера ----------

async function api(path, body) {
    const options = body === undefined
        ? { method: "GET" }
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const url = API_BASE + (body === undefined ? `${path}?session=${encodeURIComponent(SESSION)}` : path);

    let response;
    try {
        response = await fetch(url, options);
    } catch (e) {
        throw new Error("Немає зв'язку із сервером. Перевірте, що server.py запущено.");
    }
    const data = await response.json().catch(() => ({ ok: false, error: "Сервер повернув не JSON." }));
    showRaw(url, body, response.status, data);
    if (!response.ok || !data.ok) throw new Error(data.error || `Помилка ${response.status}`);
    return data;
}

// ---------- відображення ----------

function showRaw(url, body, status, data) {
    $("raw").textContent =
        `${body === undefined ? "GET" : "POST"} ${url}\n` +
        (body === undefined ? "" : `Запит:\n${JSON.stringify(body, null, 2)}\n`) +
        `\nВідповідь (HTTP ${status}):\n${JSON.stringify(data, null, 2)}`;
}

function setBalance(value) {
    $("balance").textContent = "$" + value;
}

function showError(message) {
    $("error").textContent = message;
    $("error").hidden = !message;
}

function parseCards(line) {
    return [...line.matchAll(/'([^']+)'/g)].map((m) => m[1]);
}

function renderCards(log, dealerHidden = false) {
    const box = $("cards");
    box.replaceChildren();
    // беремо останні рядки з картами: це стан руки на кінець раунду
    const rows = [["Ви", "Ваші карти"], ["Дилер", "Карти дилера"]];
    for (const [who, prefix] of rows) {
        const line = [...log].reverse().find((l) => l.startsWith(prefix));
        if (!line && !(who === "Дилер" && dealerHidden)) continue;
        const row = document.createElement("div");
        row.className = "row";
        const label = document.createElement("span");
        label.className = "who";
        label.textContent = who;
        row.append(label);
        if (!line) {                       // роздача триває: карти дилера ще закриті
            for (let i = 0; i < 2; i++) {
                const back = document.createElement("span");
                back.className = "card back";
                back.textContent = "??";
                back.setAttribute("aria-label", "закрита карта");
                row.append(back);
            }
            box.append(row);
            continue;
        }
        for (const text of parseCards(line)) {
            const card = document.createElement("span");
            card.className = "card" + (/[♥♦]/.test(text) ? " red" : "");
            card.textContent = text;
            row.append(card);
        }
        const sum = line.match(/Сума: (\d+)/);
        if (sum) {
            const total = document.createElement("span");
            total.textContent = "= " + sum[1];
            row.append(total);
        }
        box.append(row);
    }
    box.hidden = box.childElementCount === 0;
}

function renderBanner(data) {
    const banner = $("banner");
    if (data.outcome) {
        // Ті самі суми, що й у тексті гри: виплата, а в дужках — чистий результат
        const text = {
            win: `🎉 Виграш! Виплата $${data.payout} (ставка $${data.bet}, чистий прибуток +$${data.payout - data.bet})`,
            draw: `🤝 Нічия! Ставка $${data.bet} повертається`,
            lose: `❌ Програш! Ставку $${data.bet} втрачено`,
        }[data.outcome];
        banner.className = "banner " + data.outcome;
        banner.textContent = text;
    } else {
        const kind = data.profit > 0 ? "win" : (data.profit < 0 ? "lose" : "draw");
        banner.className = "banner " + kind;
        banner.textContent = `Підсумок симуляції: ${data.profit >= 0 ? "+" : "−"}$${Math.abs(data.profit)}`;
    }
    banner.hidden = false;
}

function render(data) {
    setBalance(data.balance);
    const waiting = data.finished === false;     // карти роздано, чекаємо «добрати / пас»
    setRoundInProgress(waiting);
    if (waiting) $("banner").hidden = true;
    else renderBanner(data);
    renderCards(data.log, waiting);
    $("log").textContent = data.log.join("\n");
}

// Поки роздача триває, змінити гру чи ставку не можна — доступні лише «Добрати» і «Пас»
function setRoundInProgress(active) {
    $("moves").hidden = !active;
    $("play").hidden = active;
    $("game").disabled = active;
    $("bet").disabled = active;
}

// ---------- події ----------

function updateOptions() {
    const game = $("game").value;
    $("play").textContent = (game === "21" || game === "bj") ? "Роздати карти" : "Зіграти";
    $("opt-roulette").hidden = game !== "roulette";
    $("opt-simulate").hidden = game !== "simulate";
}

async function play() {
    showError("");
    const game = $("game").value;
    const bet = Number.parseInt($("bet").value, 10);
    if (!Number.isInteger(bet) || bet <= 0) {
        showError("Введіть ставку — ціле додатне число.");
        return;
    }

    let path, body;
    if (game === "simulate") {
        path = "/api/simulate";
        body = { session: SESSION, bet, rounds: Number.parseInt($("rounds").value, 10) };
    } else if (game === "roulette") {
        path = "/api/play";
        body = { session: SESSION, game, bet, choice: $("choice").value };
    } else {
        path = "/api/deal";                        // крок 1: роздати карти
        body = { session: SESSION, game, bet };
    }

    $("play").disabled = true;
    try {
        render(await api(path, body));
    } catch (e) {
        showError(e.message);
    } finally {
        $("play").disabled = false;
    }
}

// Крок 2 карткової гри: гравець побачив карти й вирішує
async function move(action) {
    showError("");
    $("hit").disabled = $("stand").disabled = true;
    try {
        render(await api("/api/move", { session: SESSION, action }));
    } catch (e) {
        showError(e.message);
    } finally {
        $("hit").disabled = $("stand").disabled = false;
    }
}

async function resetBalance() {
    showError("");
    try {
        const data = await api("/api/reset", { session: SESSION });
        setBalance(data.balance);
        setRoundInProgress(false);
        $("banner").hidden = true;
        $("cards").hidden = true;
        $("log").textContent = "Баланс скинуто.";
    } catch (e) {
        showError(e.message);
    }
}

async function init() {
    updateOptions();
    $("game").addEventListener("change", updateOptions);
    $("play").addEventListener("click", play);
    $("reset").addEventListener("click", resetBalance);
    $("hit").addEventListener("click", () => move("hit"));
    $("stand").addEventListener("click", () => move("stand"));
    try {
        const state = await api("/api/state");
        setBalance(state.balance);
        if (state.round) {                     // сторінку оновили посеред роздачі
            $("game").value = state.round.game;
            updateOptions();
            render({ ...state.round, balance: state.balance, finished: false });
        }
    } catch (e) {
        showError(e.message);
    }
}

init();
