
import os
import json
import time
import html
import random
import threading
from flask import Flask
import telebot
from telebot import types

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
app = Flask(__name__)

DATA_FILE = "data.json"
data_lock = threading.Lock()
active_quizzes = {}

# Shop Items
SHOP_ITEMS = {
    "charm": {"name": "🍀 Lucky Charm", "price": 500, "desc": "Har jeet par +20% extra coins"},
    "vip": {"name": "👑 VIP Crown", "price": 1500, "desc": "Profile aur Leaderboard par 👑 tag"},
    "pro": {"name": "🔥 Pro Gamer", "price": 3000, "desc": "Special 🔥 Pro Gamer badge"},
}

# GK / Gaming Trivia Bank
TRIVIA_BANK = [
    ("India ki capital kya hai?", ["Mumbai", "New Delhi", "Kolkata", "Jaipur"], 1),
    ("Free Fire kis company ne banaya hai?", ["Tencent", "Garena", "Krafton", "Supercell"], 1),
    ("Python kis type ki language hai?", ["Programming", "Markup", "Database", "Styling"], 0),
    ("Solar system ka sabse bada planet kaunsa hai?", ["Earth", "Mars", "Jupiter", "Saturn"], 2),
    ("Telegram kis saal launch hua tha?", ["2011", "2013", "2015", "2017"], 1),
    ("Computer ka brain kise kehte hain?", ["RAM", "GPU", "CPU", "SSD"], 2),
    ("Cricket mein ek over mein kitni balls hoti hain?", ["4", "5", "6", "8"], 2),
    ("World ka sabse bada ocean kaunsa hai?", ["Indian", "Atlantic", "Arctic", "Pacific"], 3),
]

# ---------- 24/7 Web Server ----------
@app.route("/")
def home():
    return "Mega Telegram Game Bot 24/7 chal raha hai!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

# ---------- Data Helpers ----------
def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user(data, user_obj):
    uid = str(user_obj.id)
    name = user_obj.first_name or "Player"
    if uid not in data:
        data[uid] = {
            "name": name,
            "coins": 100,
            "xp": 0,
            "wins": 0,
            "games": 0,
            "streak": 0,
            "last_daily": 0,
            "items": []
        }
    else:
        data[uid]["name"] = name
    return data[uid]

def get_level(xp):
    return 1 + (xp // 100)

def apply_win(user, base_coins, xp_gain=20):
    bonus = 1.2 if "charm" in user["items"] else 1.0
    earned = int(base_coins * bonus)
    user["coins"] += earned
    user["xp"] += xp_gain
    user["wins"] += 1
    user["games"] += 1
    user["streak"] += 1
    return earned

def apply_loss(user):
    user["games"] += 1
    user["streak"] = 0

def safe_edit(text, chat_id, msg_id, reply_markup=None):
    try:
        bot.edit_message_text(text, chat_id, msg_id, reply_markup=reply_markup)
    except Exception:
        pass

# ---------- Menus ----------
def main_menu_markup():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🎮 Games Khelein", callback_data="games"),
        types.InlineKeyboardButton("🎁 Daily Bonus", callback_data="daily"),
        types.InlineKeyboardButton("👤 Mera Profile", callback_data="profile"),
        types.InlineKeyboardButton("🏆 Leaderboard", callback_data="lb"),
        types.InlineKeyboardButton("🛒 Shop", callback_data="shop"),
    )
    return kb

def games_menu_markup():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("🔢 Number Guess", callback_data="g_guess"),
        types.InlineKeyboardButton("✂️ Stone Paper Scissor", callback_data="g_rps"),
        types.InlineKeyboardButton("🪙 Coin Flip (Bet 50)", callback_data="g_flip"),
        types.InlineKeyboardButton("🎰 Slot Machine (30)", callback_data="g_slot"),
        types.InlineKeyboardButton("🎲 Dice Duel", callback_data="g_dice"),
        types.InlineKeyboardButton("🧠 Math / GK Quiz", callback_data="g_quiz"),
    )
    kb.add(types.InlineKeyboardButton("🏠 Main Menu", callback_data="menu"))
    return kb

# ---------- Commands ----------
@bot.message_handler(commands=["start", "menu", "play"])
def cmd_start(message):
    with data_lock:
        data = load_data()
        user = get_user(data, message.from_user)
        save_data(data)
    name = html.escape(user["name"])
    text = (
        f"🎮 <b>Welcome {name}!</b>\n\n"
        f"💰 <b>Coins:</b> {user['coins']}\n"
        f"⭐ <b>Level:</b> {get_level(user['xp'])}\n\n"
        "Niche diye gaye buttons se game chunein ya bonus claim karein:"
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu_markup())

@bot.message_handler(commands=["gift"])
def cmd_gift(message):
    if not message.reply_to_message:
        bot.reply_to(message, "ℹ️ Kisi player ke message par reply karke likhein:\n<code>/gift 100</code>")
        return

    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "❌ Sahi amount likhein. Example: <code>/gift 50</code>")
        return

    amount = int(parts[1])
    sender = message.from_user
    receiver = message.reply_to_message.from_user

    if amount <= 0:
        bot.reply_to(message, "❌ Amount 0 se zyada hona chahiye.")
        return
    if sender.id == receiver.id or receiver.is_bot:
        bot.reply_to(message, "❌ Aap khud ko ya bot ko coins gift nahi kar sakte.")
        return

    with data_lock:
        data = load_data()
        s_user = get_user(data, sender)
        r_user = get_user(data, receiver)
        if s_user["coins"] < amount:
            bot.reply_to(message, f"❌ Aapke paas sirf <b>{s_user['coins']}</b> coins hain!")
            return
        s_user["coins"] -= amount
        r_user["coins"] += amount
        save_data(data)

    bot.reply_to(
        message,
        f"🎁 <b>{html.escape(s_user['name'])}</b> ne <b>{html.escape(r_user['name'])}</b> ko <b>{amount} coins</b> gift kiye!"
    )

# ---------- Callback Handler ----------
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    cid = call.message.chat.id
    mid = call.message.message_id
    cb = call.data

    with data_lock:
        data = load_data()
        user = get_user(data, call.from_user)

        # ----- MAIN MENU -----
        if cb == "menu":
            bot.answer_callback_query(call.id)
            text = (
                f"🎮 <b>Mega Game Hub</b>\n\n"
                f"👤 <b>Player:</b> {html.escape(user['name'])}\n"
                f"💰 <b>Coins:</b> {user['coins']} | ⭐ <b>Level:</b> {get_level(user['xp'])}"
            )
            safe_edit(text, cid, mid, main_menu_markup())

        # ----- GAMES LIST -----
        elif cb == "games":
            bot.answer_callback_query(call.id)
            safe_edit("🕹 <b>Koi bhi Game chunein:</b>", cid, mid, games_menu_markup())

        # ----- DAILY BONUS -----
        elif cb == "daily":
            now = int(time.time())
            diff = now - user["last_daily"]
            if diff < 86400:
                rem = 86400 - diff
                hrs = rem // 3600
                mins = (rem % 3600) // 60
                bot.answer_callback_query(call.id, f"⏳ Agla bonus {hrs}h {mins}m baad milega!", show_alert=True)
            else:
                user["coins"] += 200
                user["last_daily"] = now
                save_data(data)
                bot.answer_callback_query(call.id, "🎉 +200 Coins mil gaye!", show_alert=True)
                safe_edit(
                    f"🎁 <b>Daily Bonus Claimed!</b>\n\nAapko <b>+200 coins</b> mile.\n💰 Total Coins: <b>{user['coins']}</b>",
                    cid, mid, main_menu_markup()
                )

        # ----- PROFILE -----
        elif cb == "profile":
            bot.answer_callback_query(call.id)
            badges = []
            if "vip" in user["items"]:
                badges.append("👑 VIP")
            if "pro" in user["items"]:
                badges.append("🔥 Pro Gamer")
            if "charm" in user["items"]:
                badges.append("🍀 Lucky Charm")
            badge_str = ", ".join(badges) if badges else "Koi nahi (Shop dekhein)"
            win_rate = int((user["wins"] / user["games"]) * 100) if user["games"] > 0 else 0

            text = (
                f"👤 <b>Player Profile</b>\n"
                f"━━━━━━━━━━━━━━\n"
                f"🏷 <b>Name:</b> {html.escape(user['name'])}\n"
                f"💰 <b>Coins:</b> {user['coins']}\n"
                f"⭐ <b>Level:</b> {get_level(user['xp'])} ({user['xp']} XP)\n"
                f"🏆 <b>Wins:</b> {user['wins']} / {user['games']} ({win_rate}%)\n"
                f"🔥 <b>Current Streak:</b> {user['streak']}\n"
                f"🎒 <b>Items:</b> {badge_str}"
            )
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🏠 Main Menu", callback_data="menu"))
            safe_edit(text, cid, mid, kb)

        # ----- LEADERBOARD -----
        elif cb == "lb":
            bot.answer_callback_query(call.id)
            top = sorted(data.values(), key=lambda x: x["coins"], reverse=True)[:10]
            lines = ["🏆 <b>Top 10 Richest Players</b>\n━━━━━━━━━━━━━━"]
            medals = ["🥇", "🥈", "🥉"]
            for idx, p in enumerate(top):
                rank = medals[idx] if idx < 3 else f"{idx + 1}."
                vip_tag = "👑 " if "vip" in p.get("items", []) else ""
                lines.append(f"{rank} {vip_tag}<b>{html.escape(p['name'])}</b> — 💰 {p['coins']}")
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🏠 Main Menu", callback_data="menu"))
            safe_edit("\n".join(lines), cid, mid, kb)

        # ----- SHOP -----
        elif cb == "shop":
            bot.answer_callback_query(call.id)
            lines = [f"🛒 <b>Item Shop</b> (💰 Aapke Coins: {user['coins']})\n━━━━━━━━━━━━━━"]
            kb = types.InlineKeyboardMarkup(row_width=1)
            for key, item in SHOP_ITEMS.items():
                owned = key in user["items"]
                status = "✅ Owned" if owned else f"💰 {item['price']} Coins"
                lines.append(f"• <b>{item['name']}</b> ({status})\n  <i>{item['desc']}</i>")
                if not owned:
                    kb.add(types.InlineKeyboardButton(f"Buy {item['name']} ({item['price']})", callback_data=f"buy_{key}"))
            kb.add(types.InlineKeyboardButton("🏠 Main Menu", callback_data="menu"))
            safe_edit("\n".join(lines), cid, mid, kb)

        elif cb.startswith("buy_"):
            item_key = cb.split("_")[1]
            item = SHOP_ITEMS.get(item_key)
            if not item:
                bot.answer_callback_query(call.id)
                return
            if item_key in user["items"]:
                bot.answer_callback_query(call.id, "✅ Ye item aapke paas pehle se hai!", show_alert=True)
            elif user["coins"] < item["price"]:
                bot.answer_callback_query(call.id, f"❌ Kam coins! Aapko {item['price']} coins chahiye.", show_alert=True)
            else:
                user["coins"] -= item["price"]
                user["items"].append(item_key)
                save_data(data)
                bot.answer_callback_query(call.id, f"🎉 {item['name']} khareed liya!", show_alert=True)
                kb = types.InlineKeyboardMarkup()
                kb.add(
                    types.InlineKeyboardButton("🛒 Back to Shop", callback_data="shop"),
                    types.InlineKeyboardButton("🏠 Main Menu", callback_data="menu")
                )
                safe_edit(f"✅ <b>Purchase Successful!</b>\n\nAapne <b>{item['name']}</b> unlock kar liya!\n💰 Bache huye coins: <b>{user['coins']}</b>", cid, mid, kb)

        # ===== GAME 1: NUMBER GUESS =====
        elif cb == "g_guess":
            bot.answer_callback_query(call.id)
            kb = types.InlineKeyboardMarkup(row_width=5)
            kb.add(*[types.InlineKeyboardButton(str(i), callback_data=f"guess_{i}") for i in range(1, 6)])
            kb.add(types.InlineKeyboardButton("🔙 Games", callback_data="games"))
            safe_edit("🔢 <b>Number Guess</b>\n1 se 5 ke beech number guess karo (+50 Coins):", cid, mid, kb)

        elif cb.startswith("guess_"):
            bot.answer_callback_query(call.id)
            pick = int(cb.split("_")[1])
            ans = random.randint(1, 5)
            if pick == ans:
                earned = apply_win(user, 50)
                res = f"🎉 <b>Sahi Jawab!</b> Number <b>{ans}</b> hi tha!\n💰 +{earned} Coins | 🔥 Streak: {user['streak']}"
            else:
                apply_loss(user)
                res = f"❌ <b>Galat!</b> Tumne <b>{pick}</b> chuna, sahi number <b>{ans}</b> tha."
            save_data(data)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🔁 Phir Khelein", callback_data="g_guess"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(res, cid, mid, kb)

        # ===== GAME 2: STONE PAPER SCISSOR =====
        elif cb == "g_rps":
            bot.answer_callback_query(call.id)
            kb = types.InlineKeyboardMarkup(row_width=3)
            kb.add(
                types.InlineKeyboardButton("🪨 Stone", callback_data="rps_rock"),
                types.InlineKeyboardButton("📄 Paper", callback_data="rps_paper"),
                types.InlineKeyboardButton("✂️ Scissor", callback_data="rps_scissor"),
            )
            kb.add(types.InlineKeyboardButton("🔙 Games", callback_data="games"))
            safe_edit("✂️ <b>Stone Paper Scissor</b>\nApni chaal chunein (+40 Coins):", cid, mid, kb)

        elif cb.startswith("rps_"):
            bot.answer_callback_query(call.id)
            moves = {"rock": "🪨 Stone", "paper": "📄 Paper", "scissor": "✂️ Scissor"}
            u_move = cb.split("_")[1]
            b_move = random.choice(list(moves.keys()))

            if u_move == b_move:
                res = f"🤝 <b>Draw!</b> Dono ne {moves[u_move]} chuna."
            elif (u_move == "rock" and b_move == "scissor") or \
                 (u_move == "paper" and b_move == "rock") or \
                 (u_move == "scissor" and b_move == "paper"):
                earned = apply_win(user, 40)
                res = f"🎉 <b>Tum Jeet Gaye!</b>\nTum: {moves[u_move]} vs Bot: {moves[b_move]}\n💰 +{earned} Coins"
            else:
                apply_loss(user)
                res = f"😢 <b>Bot Jeet Gaya!</b>\nTum: {moves[u_move]} vs Bot: {moves[b_move]}"
            save_data(data)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🔁 Phir Khelein", callback_data="g_rps"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(res, cid, mid, kb)

        # ===== GAME 3: COIN FLIP (BET 50) =====
        elif cb == "g_flip":
            bot.answer_callback_query(call.id)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🟡 Heads", callback_data="flip_Heads"),
                types.InlineKeyboardButton("⚪ Tails", callback_data="flip_Tails"),
            )
            kb.add(types.InlineKeyboardButton("🔙 Games", callback_data="games"))
            safe_edit(f"🪙 <b>Coin Flip (Bet: 50 Coins)</b>\nJeetne par <b>2x (100 Coins)</b> milenge!\n💰 Balance: {user['coins']}", cid, mid, kb)

        elif cb.startswith("flip_"):
            if user["coins"] < 50:
                bot.answer_callback_query(call.id, "❌ Bet ke liye kam se kam 50 coins chahiye!", show_alert=True)
                return
            bot.answer_callback_query(call.id)
            choice = cb.split("_")[1]
            result = random.choice(["Heads", "Tails"])
            if choice == result:
                earned = apply_win(user, 50)
                res = f"🪙 Coin gira: <b>{result}</b>!\n🎉 <b>Jeet Gaye!</b> +{earned} Coins\n💰 Balance: {user['coins']}"
            else:
                user["coins"] -= 50
                apply_loss(user)
                res = f"🪙 Coin gira: <b>{result}</b>!\n💸 <b>Haar Gaye!</b> -50 Coins\n💰 Balance: {user['coins']}"
            save_data(data)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🔁 Dobara Flip", callback_data="g_flip"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(res, cid, mid, kb)

        # ===== GAME 4: SLOT MACHINE =====
        elif cb == "g_slot":
            bot.answer_callback_query(call.id)
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(
                types.InlineKeyboardButton("🎰 SPIN (30 Coins)", callback_data="slot_spin"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(
                f"🎰 <b>Jackpot Slot Machine</b>\n\n"
                f"• 3 Match = <b>+300 Coins (JACKPOT!)</b>\n"
                f"• 2 Match = <b>+60 Coins</b>\n"
                f"💰 Aapke Coins: <b>{user['coins']}</b>",
                cid, mid, kb
            )

        elif cb == "slot_spin":
            if user["coins"] < 30:
                bot.answer_callback_query(call.id, "❌ Spin ke liye 30 coins chahiye!", show_alert=True)
                return
            bot.answer_callback_query(call.id)
            user["coins"] -= 30
            symbols = ["🍒", "🍋", "🍉", "⭐", "💎", "7️⃣"]
            s1, s2, s3 = random.choices(symbols, k=3)
            board = f"🎰 [ {s1} | {s2} | {s3} ]"

            if s1 == s2 == s3:
                earned = apply_win(user, 300, xp_gain=50)
                res = f"{board}\n\n💥 <b>JACKPOT!!</b> +{earned} Coins!"
            elif s1 == s2 or s2 == s3 or s1 == s3:
                earned = apply_win(user, 60, xp_gain=15)
                res = f"{board}\n\n✨ <b>2 Match!</b> +{earned} Coins!"
            else:
                apply_loss(user)
                res = f"{board}\n\n😅 Koi match nahi! -30 Coins"
            res += f"\n💰 Balance: <b>{user['coins']}</b>"
            save_data(data)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🎰 Spin Again", callback_data="slot_spin"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(res, cid, mid, kb)

        # ===== GAME 5: DICE DUEL =====
        elif cb == "g_dice":
            bot.answer_callback_query(call.id)
            u_roll = random.randint(1, 6)
            b_roll = random.randint(1, 6)
            if u_roll > b_roll:
                earned = apply_win(user, 50)
                res = f"🎲 <b>Dice Duel</b>\nTumhara Dice: <b>{u_roll}</b> | Bot ka Dice: <b>{b_roll}</b>\n\n🎉 <b>Tum Jeet Gaye!</b> +{earned} Coins"
            elif u_roll < b_roll:
                apply_loss(user)
                res = f"🎲 <b>Dice Duel</b>\nTumhara Dice: <b>{u_roll}</b> | Bot ka Dice: <b>{b_roll}</b>\n\n😢 <b>Bot Jeet Gaya!</b>"
            else:
                res = f"🎲 <b>Dice Duel</b>\nDono ka <b>{u_roll}</b> aaya — 🤝 <b>Draw!</b>"
            save_data(data)
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(
                types.InlineKeyboardButton("🎲 Roll Again", callback_data="g_dice"),
                types.InlineKeyboardButton("🔙 Games", callback_data="games")
            )
            safe_edit(res, cid, mid, kb)

        # ===== GAME 6: MATH + GK QUIZ =====
        elif cb == "g_quiz":
            bot.answer_callback_query(call.id)
            if random.random() < 0.5:
                a, b = random.randint(4, 25), random.randint(3, 15)
                op = random.c
