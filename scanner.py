import os, json, time, requests

TG_TOKEN = os.environ["TG_TOKEN"]
TG_CHAT = os.environ["TG_CHAT_ID"]
BASE = "https://www.okx.com"

TOP_N = 120          # сколько монет по объёму сканировать
BAR = "2H"          # таймфрейм
LOOKBACK = 60       # свечей для поиска ноги
MIN_LEG = 0.12      # минимальная нога вниз, 10%
ZONE = (0.5, 0.786) # зона отката по Фибо
EMA_LEN = 50
MIN_RR = 1.5
STATE = "state.json"


def api(path, **p):
    r = requests.get(BASE + path, params=p, timeout=15)
    r.raise_for_status()
    return r.json()["data"]


def ema(vals, n):
    k = 2 / (n + 1)
    e = vals[0]
    for v in vals[1:]:
        e = v * k + e * (1 - k)
    return e


def tg(text):
    requests.post(
        f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
        json={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML"},
        timeout=15,
    )


def main():
    try:
        sent = json.load(open(STATE))
    except Exception:
        sent = {}

    tick = [t for t in api("/api/v5/market/tickers", instType="SWAP")
            if t["instId"].endswith("-USDT-SWAP")]
    tick.sort(key=lambda t: float(t["volCcy24h"]) * float(t["last"]), reverse=True)

    for t in tick[:TOP_N]:
        sym = t["instId"]
        try:
            rows = api("/api/v5/market/candles", instId=sym, bar=BAR, limit=300)[::-1]
        except Exception:
            continue
        time.sleep(0.12)
        if len(rows) < 100:
            continue

        ts = [int(r[0]) for r in rows]
        hi = [float(r[2]) for r in rows]
        lo = [float(r[3]) for r in rows]
        cl = [float(r[4]) for r in rows]
        price = cl[-1]

        w = len(rows) - LOOKBACK
        iH = max(range(w, len(rows)), key=lambda i: hi[i])
        if iH >= len(rows) - 3:
            continue
        H = hi[iH]
        iL = min(range(iH, len(rows)), key=lambda i: lo[i])
        L = lo[iL]
        if iL <= iH or (H - L) / H < MIN_LEG:
            continue

        leg = H - L
        r = (price - L) / leg
        if not (ZONE[0] <= r <= ZONE[1]):
            continue
        if price > ema(cl, EMA_LEN):  # фильтр тренда
            continue

        stop = H * 1.002
        rr = (price - L) / (stop - price)
        if rr < MIN_RR:
            continue

        key = f"{sym}_{ts[iH]}"
        if key in sent:
            continue
        sent[key] = int(time.time())
        name = sym.replace("-USDT-SWAP", "")
        tg(
            f"🔻 <b>{name}/USDT</b> шорт-сетап ({BAR})\n"
            f"Откат Фибо: {r:.2f}\n"
            f"Нога: {H:.6g} → {L:.6g} ({(H-L)/H*100:.1f}%)\n"
            f"Цена: {price:.6g}\n"
            f"Стоп: {stop:.6g}\n"
            f"TP1: {L:.6g} | TP2: {L - 0.272 * leg:.6g}\n"
            f"R:R до TP1 = {rr:.2f}\n"
            f"Жди триггер на 15-30м (sweep + CHoCH)."
        )

    # чистим записи старше 14 дней
    now = time.time()
    sent = {k: v for k, v in sent.items() if now - v < 14 * 86400}
    json.dump(sent, open(STATE, "w"))


main()
