import re
import requests
import sqlite3
from datetime import date

from aiogram import Bot, Dispatcher, types
from aiogram.utils import executor

# =========================
# CONFIG
# =========================

BOT_TOKEN = "8613882963:AAGrEiItlMMFMu4aP7kR4EkHnwMmSXZNBKY"
ADMIN_USERNAME = "userzubik"
DAILY_LIMIT = 10

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot)

# =========================
# DB
# =========================

db = sqlite3.connect("bot.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    requests INTEGER DEFAULT 0,
    last_reset TEXT DEFAULT ''
)
""")

db.commit()

def ensure_user(uid):
    cur.execute("INSERT OR IGNORE INTO users (id, requests, last_reset) VALUES (?, 0, '')", (uid,))
    db.commit()

def get_data(uid):
    cur.execute("SELECT requests, last_reset FROM users WHERE id=?", (uid,))
    return cur.fetchone()

def reset_if_needed(uid):
    today = str(date.today())
    data = get_data(uid)

    if not data:
        ensure_user(uid)
        return

    req, last = data

    if last != today:
        cur.execute("UPDATE users SET requests=0, last_reset=? WHERE id=?", (today, uid))
        db.commit()

def can_use(uid):
    reset_if_needed(uid)
    req, _ = get_data(uid)

    return req < DAILY_LIMIT

def add_req(uid):
    cur.execute("UPDATE users SET requests = requests + 1 WHERE id=?", (uid,))
    db.commit()

def add_requests(uid, amount):
    cur.execute("UPDATE users SET requests = requests + ? WHERE id=?", (amount, uid))
    db.commit()

def get_requests(uid):
    cur.execute("SELECT requests FROM users WHERE id=?", (uid,))
    return cur.fetchone()[0]

def get_users():
    return [x[0] for x in cur.execute("SELECT id FROM users").fetchall()]

# =========================
# NFT LOGIC
# =========================

def parse(url):
    if "getgems" not in url:
        return None, None

    m = re.search(r"collection/([^/]+)/item/([^/]+)", url)
    if not m:
        return None, None

    return m.group(1), m.group(2)


def floor(collection):
    try:
        r = requests.get(f"https://api.getgems.io/v1/collections/{collection}")
        return float(r.json().get("floorPrice", 0))
    except:
        return 0


def item(collection, item_id):
    try:
        r = requests.get(f"https://api.getgems.io/v1/items/{collection}/{item_id}")
        return r.json()
    except:
        return {}


def score(traits):
    s = 0
    rare = ["gold", "rare", "legendary", "black", "glow"]

    for t in traits:
        v = str(t.get("value", "")).lower()
        s += 0.3 if any(x in v for x in rare) else 0.05

    return s


def analyze(url):
    col, id_ = parse(url)

    if not col:
        return None

    f = floor(col)
    data = item(col, id_)

    traits = data.get("attributes", [])
    s = score(traits)

    return {
        "floor": f,
        "price": round(f * (1 + s), 2)
    }

# =========================
# START
# =========================

START_TEXT = """
💎 NFT Calculator Bot

Отправь NFT ссылку — я посчитаю цену 🚀

Работаю через TON
"""

@dp.message_handler(commands=["start"])
async def start(msg: types.Message):
    ensure_user(msg.from_user.id)
    await msg.answer(START_TEXT)

# =========================
# NFT HANDLER + LIMIT
# =========================

@dp.message_handler()
async def handle(msg: types.Message):

    if msg.text.startswith("/"):
        return

    uid = msg.from_user.id
    ensure_user(uid)

    # лимит
    if msg.from_user.username != ADMIN_USERNAME:

        if not can_use(uid):
            await msg.answer("❌ Лимит 10 запросов в день исчерпан")
            return

        add_req(uid)

    res = analyze(msg.text)

    if not res:
        await msg.answer("❌ Не распознал NFT")
        return

    await msg.answer(
        f"💎 NFT RESULT\n\n"
        f"Floor: {res['floor']} TON\n"
        f"Price: {res['price']} TON\n\n"
        f"Used: {get_requests(uid)}/{DAILY_LIMIT}"
    )

# =========================
# ADMIN POST
# =========================@dp.message_handler(commands=["post"])
async def post(msg: types.Message):

    if msg.from_user.username != ADMIN_USERNAME:
        await msg.answer("❌ Нет доступа")
        return

    text = msg.get_args()
    users = get_users()

    for u in users:
        try:
            await bot.send_message(u, f"📢 {text}")
        except:
            pass

    await msg.answer("✅ Рассылка отправлена")

# =========================
# ADMIN GIVE
# =========================

@dp.message_handler(commands=["give"])
async def give(msg: types.Message):

    if msg.from_user.username != ADMIN_USERNAME:
        await msg.answer("❌ Нет доступа")
        return

    try:
        parts = msg.get_args().split()
        uid = int(parts[0])
        amount = int(parts[1])
    except:
        await msg.answer("Формат: /give user_id amount")
        return

    add_requests(uid, amount)

    await msg.answer(f"✅ Выдано {amount} запросов пользователю {uid}")

# =========================
# RUN
# =========================

if name == "main":
    executor.start_polling(dp)
