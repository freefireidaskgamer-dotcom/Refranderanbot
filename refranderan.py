import json
import os
import random
import time
import telebot
from telebot import types

# ================= CONFIG =================
BOT_TOKEN = "9031674115:AAGXSypdwYurinQ0Z9_ogx32fG4GhPLAa_8"
ADMIN_ID = 7161571409
DB_FILE = "cyber_refer_earn_db.json"

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
user_states = {}  # uid -> {"step": ..., "temp": ...}

RANDOM_EMOJIS = [
    "🌚", "♥️", "🙏", "❤️", "🫶", "🫠", "🥰", "😁", "🙂", "🤣",
    "👍", "😊", "😃", "😚", "😘", "🤑", "😝", "🤗", "😜", "🫤",
    "🫡", "🫣", "🤔", "🤐", "🤥", "😮‍💨", "😔", "😐", "😒", "😑",
    "😬", "🥵", "🤒", "☹️", "🥴", "🤓", "🙁", "🧐", "🥶", "😷",
    "😦", "👾", "🤡", "🙀", "🤚", "😾", "👺", "😓", "😥", "😣",
]


# ================= STYLIZED FONT & UI HELPERS =================
def bfont(text: str) -> str:
    mapping = {
        "A": "𝗔", "B": "𝗕", "C": "𝗖", "D": "𝗗", "E": "𝗘", "F": "𝗙", "G": "𝗚",
        "H": "𝗛", "I": "𝗜", "J": "𝗝", "K": "𝗞", "L": "𝗟", "M": "𝗠", "N": "𝗡",
        "O": "𝗢", "P": "𝗣", "Q": "𝗤", "R": "𝗥", "S": "𝗦", "T": "𝗧", "U": "𝗨",
        "V": "𝗩", "W": "𝗪", "X": "𝗫", "Y": "𝗬", "Z": "𝗭",
        "a": "𝗮", "b": "𝗯", "c": "𝗰", "d": "𝗱", "e": "𝗲", "f": "𝗳", "g": "𝗴",
        "h": "𝗵", "i": "𝗶", "j": "𝗷", "k": "𝗸", "l": "𝗹", "m": "𝗺", "n": "𝗻",
        "o": "𝗼", "p": "𝗽", "q": "𝗾", "r": "𝗿", "s": "𝘀", "t": "𝘁", "u": "𝘂",
        "v": "𝘃", "w": "𝘄", "x": "𝘅", "y": "𝘆", "z": "𝘇",
        "0": "𝟬", "1": "𝟭", "2": "𝟮", "3": "𝟯", "4": "𝟰",
        "5": "𝟱", "6": "𝟲", "7": "𝟳", "8": "𝟴", "9": "𝟵",
    }
    return "".join(mapping.get(ch, ch) for ch in str(text))


def card(title: str, body_lines: list[str]) -> str:
    inner = "\n".join(body_lines)
    return (
        f"╔══════════════════════════╗\n"
        f"   {title}\n"
        f"╚══════════════════════════╝\n"
        f"{inner}\n"
        f"────────────────────────────"
    )


def anim_flash(chat_id):
    """Sends 1 random emoji for 0.5s and removes it."""
    emo = random.choice(RANDOM_EMOJIS)
    msg = bot.send_message(chat_id, emo)
    time.sleep(0.5)
    try:
        bot.delete_message(chat_id, msg.message_id)
    except Exception:
        pass


# ================= DATABASE =================
def load_db():
    if not os.path.exists(DB_FILE):
        return {
            "settings": {
                "currency": "₹",
                "refer_bonus": 10,
                "daily_bonus": 5,
                "min_withdraw": 50,
                "min_bet": 5,
                "win_multiplier": 2,
            },
            "channels": [],
            "users": {},
            "withdrawals": {},
            "w_counter": 0,
        }
    with open(DB_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    data.setdefault("settings", {})
    data["settings"].setdefault("currency", "₹")
    data["settings"].setdefault("refer_bonus", 10)
    data["settings"].setdefault("daily_bonus", 5)
    data["settings"].setdefault("min_withdraw", 50)
    data["settings"].setdefault("min_bet", 5)
    data["settings"].setdefault("win_multiplier", 2)
    data.setdefault("channels", [])
    data.setdefault("users", {})
    data.setdefault("withdrawals", {})
    data.setdefault("w_counter", 0)
    return data


def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def is_admin(uid) -> bool:
    return int(uid) == int(ADMIN_ID)


def get_unjoined_channels(user_id: int, channels: list[dict]) -> list[dict]:
    missing = []
    for ch in channels:
        cid = ch["chat_id"]
        try:
            member = bot.get_chat_member(cid, user_id)
            if member.status in ("left", "kicked"):
                missing.append(ch)
            elif member.status == "restricted" and getattr(member, "is_member", False) is False:
                missing.append(ch)
        except Exception:
            missing.append(ch)
    return missing


def parse_channel_input(raw_text: str):
    """Accepts @username, https://t.me/username, https://t.me/+invitehash, or -100chat_id."""
    txt = raw_text.strip()
    chat_target = None
    link = None
    title = None

    if txt.startswith("https://t.me/") or txt.startswith("http://t.me/"):
        link = txt
        slug = txt.split("t.me/", 1)[1].split("?", 1)[0].strip("/")
        if slug.startswith("+") or slug.startswith("joinchat/"):
            chat_target = None
            title = "Private Channel"
        else:
            chat_target = f"@{slug}" if not slug.startswith("@") else slug
            title = chat_target
    elif txt.startswith("@"):
        chat_target = txt
        link = f"https://t.me/{txt.lstrip('@')}"
        title = txt
    elif txt.lstrip("-").isdigit():
        chat_target = int(txt)
        title = f"Channel {txt}"
        link = "https://t.me/"
    else:
        return None

    if chat_target is not None:
        try:
            chat_obj = bot.get_chat(chat_target)
            chat_target = chat_obj.id
            title = chat_obj.title or title
            if chat_obj.username:
                link = f"https://t.me/{chat_obj.username}"
            elif not link or link == "https://t.me/":
                try:
                    inv = bot.export_chat_invite_link(chat_obj.id)
                    if inv:
                        link = inv
                except Exception:
                    pass
        except Exception:
            pass

    if not link:
        link = "https://t.me/"

    return {
        "chat_id": chat_target if chat_target is not None else txt,
        "title": title or "Channel",
        "link": link,
    }


def register_user_if_needed(db, user, referrer_id=None):
    uid = str(user.id)
    if uid not in db["users"]:
        ref_by = None
        if referrer_id and str(referrer_id) != uid and str(referrer_id) in db["users"]:
            ref_by = str(referrer_id)

        db["users"][uid] = {
            "name": user.first_name or "User",
            "username": user.username or "",
            "balance": 0,
            "total_earned": 0,
            "referrals": 0,
            "referred_by": ref_by,
            "last_daily": 0,
            "joined_at": int(time.time()),
            "verified": False,
            "welcomed": False,
        }
    else:
        db["users"][uid]["name"] = user.first_name or db["users"][uid]["name"]
        db["users"][uid]["username"] = user.username or db["users"][uid]["username"]


def complete_verification_and_notify(db, user):
    uid = str(user.id)
    u = db["users"][uid]
    if u.get("welcomed"):
        return

    u["verified"] = True
    u["welcomed"] = True
    cur = db["settings"]["currency"]
    ref_bonus = db["settings"]["refer_bonus"]

    ref_by = u.get("referred_by")
    ref_name_txt = "None"
    if ref_by and ref_by in db["users"]:
        db["users"][ref_by]["balance"] += ref_bonus
        db["users"][ref_by]["total_earned"] += ref_bonus
        db["users"][ref_by]["referrals"] += 1
        ref_name_txt = f"{db['users'][ref_by]['name']} (<code>{ref_by}</code>)"
        try:
            bot.send_message(
                int(ref_by),
                card(
                    f"🎉 {bfont('NEW REFERRAL BONUS')}",
                    [
                        f"👤 {bfont('USER')}: <b>{user.first_name}</b>",
                        f"💰 {bfont('REWARD')}: <b>+{cur}{ref_bonus}</b>",
                        f"👥 {bfont('TOTAL REFS')}: <b>{db['users'][ref_by]['referrals']}</b>",
                    ],
                ),
            )
        except Exception:
            pass

    uname = f"@{user.username}" if user.username else "No Username"
    try:
        bot.send_message(
            ADMIN_ID,
            card(
                f"🆕 {bfont('NEW VERIFIED USER')}",
                [
                    f"👤 {bfont('NAME')}: <b>{user.first_name}</b>",
                    f"🔗 {bfont('USERNAME')}: <b>{uname}</b>",
                    f"🆔 {bfont('USER ID')}: <code>{user.id}</code>",
                    f"🤝 {bfont('REFERRED BY')}: {ref_name_txt}",
                ],
            ),
        )
    except Exception:
        pass


# ================= KEYBOARDS =================
def main_menu(uid):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton(f"💰 {bfont('BALANCE')}"),
        types.KeyboardButton(f"🔗 {bfont('REFER & EARN')}"),
    )
    kb.add(
        types.KeyboardButton(f"🎲 {bfont('PLAY & EARN')}"),
        types.KeyboardButton(f"🎁 {bfont('DAILY BONUS')}"),
    )
    kb.add(
        types.KeyboardButton(f"💸 {bfont('WITHDRAW')}"),
        types.KeyboardButton(f"🏆 {bfont('TOP USERS')}"),
    )
    if is_admin(uid):
        kb.add(types.KeyboardButton(f"🛠 {bfont('ADMIN PANEL')}"))
    return kb


def join_gate_keyboard(missing_channels: list[dict]) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for idx, ch in enumerate(missing_channels, 1):
        title = ch.get("title") or f"Channel {idx}"
        link = ch.get("link") or "https://t.me/"
        kb.add(types.InlineKeyboardButton(f"📢 {bfont('JOIN')} {title}", url=link))
    kb.add(types.InlineKeyboardButton(f"✅ {bfont('VERIFY JOINED')}", callback_data="verify_joins"))
    return kb


def admin_panel_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"➕ {bfont('ADD CHANNEL')}", callback_data="adm_add_ch"),
        types.InlineKeyboardButton(f"🗑 {bfont('DEL CHANNEL')}", callback_data="adm_del_ch"),
    )
    kb.add(
        types.InlineKeyboardButton(f"🔗 {bfont('SET REFER AMT')}", callback_data="adm_set_ref"),
        types.InlineKeyboardButton(f"🎁 {bfont('SET DAILY AMT')}", callback_data="adm_set_daily"),
    )
    kb.add(
        types.InlineKeyboardButton(f"💸 {bfont('SET MIN WD')}", callback_data="adm_set_minwd"),
        types.InlineKeyboardButton(f"🎲 {bfont('SET MIN BET')}", callback_data="adm_set_minbet"),
    )
    kb.add(
        types.InlineKeyboardButton(f"📋 {bfont('LIST CHANNELS')}", callback_data="adm_list_ch"),
        types.InlineKeyboardButton(f"💵 {bfont('EDIT USER BAL')}", callback_data="adm_edit_bal"),
    )
    kb.add(
        types.InlineKeyboardButton(f"📢 {bfont('BROADCAST')}", callback_data="adm_bcast"),
    )
    return kb


def withdraw_admin_keyboard(wid: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"✅ {bfont('APPROVE')}", callback_data=f"wd_app_{wid}"),
        types.InlineKeyboardButton(f"❌ {bfont('REJECT')}", callback_data=f"wd_rej_{wid}"),
    )
    return kb


def check_access_or_prompt(chat_id, user, db) -> bool:
    if is_admin(user.id):
        return True
    missing = get_unjoined_channels(user.id, db["channels"])
    if missing:
        bot.send_message(
            chat_id,
            card(
                f"🔒 {bfont('CHANNEL VERIFICATION')}",
                [
                    f"⚡ {bfont('ACCESS LOCKED')}",
                    f"Niche diye gaye <b>unjoined channels</b> join karein:",
                ],
            ),
            reply_markup=join_gate_keyboard(missing),
        )
        return False

    if not db["users"].get(str(user.id), {}).get("welcomed"):
        complete_verification_and_notify(db, user)
        save_db(db)
    return True


# ================= START & VERIFY =================
@bot.message_handler(commands=["start"])
def on_start(message):
    anim_flash(message.chat.id)
    parts = message.text.split()
    ref_id = parts[1] if len(parts) > 1 else None

    db = load_db()
    register_user_if_needed(db, message.from_user, referrer_id=ref_id)
    save_db(db)

    if not is_admin(message.from_user.id):
        missing = get_unjoined_channels(message.from_user.id, db["channels"])
        if missing:
            bot.send_message(
                message.chat.id,
                card(
                    f"🚀 {bfont('WELCOME TO CYBER EARN')}",
                    [
                        f"👋 {bfont('HELLO')} <b>{message.from_user.first_name}</b>!",
                        f"Bot unlock karne ke liye channels join karein:",
                    ],
                ),
                reply_markup=join_gate_keyboard(missing),
            )
            return
        complete_verification_and_notify(db, message.from_user)
        save_db(db)

    s = db["settings"]
    bot.send_message(
        message.chat.id,
        card(
            f"⚡ {bfont('MAIN DASHBOARD')}",
            [
                f"👋 {bfont('WELCOME')} <b>{message.from_user.first_name}</b>!",
                f"🔗 {bfont('REFER BONUS')}: <b>{s['currency']}{s['refer_bonus']}</b>",
                f"🎁 {bfont('DAILY BONUS')}: <b>{s['currency']}{s['daily_bonus']}</b>",
                f"🎲 {bfont('MIN BET')}: <b>{s['currency']}{s['min_bet']}</b>",
                f"💸 {bfont('MIN WITHDRAW')}: <b>{s['currency']}{s['min_withdraw']}</b>",
            ],
        ),
        reply_markup=main_menu(message.from_user.id),
    )


@bot.callback_query_handler(func=lambda c: c.data == "verify_joins")
def on_verify_joins(call):
    anim_flash(call.message.chat.id)
    db = load_db()
    register_user_if_needed(db, call.from_user)

    missing = get_unjoined_channels(call.from_user.id, db["channels"])
    if missing:
        save_db(db)
        try:
            bot.edit_message_text(
                card(
                    f"⚠️ {bfont('STILL NOT JOINED')}",
                    [
                        f"Abhi bhi <b>{len(missing)}</b> channel join karna baaki hai!",
                        f"Sirf wahi channels niche dikh rahe hain jo join nahi kiye:",
                    ],
                ),
                call.message.chat.id,
                call.message.message_id,
                reply_markup=join_gate_keyboard(missing),
            )
        except Exception:
            pass
        return

    complete_verification_and_notify(db, call.from_user)
    save_db(db)
    s = db["settings"]

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

    bot.send_message(
        call.message.chat.id,
        card(
            f"🔓 {bfont('VERIFIED & UNLOCKED')}",
            [
                f"🎉 {bfont('WELCOME')} <b>{call.from_user.first_name}</b>!",
                f"🔗 {bfont('REFER BONUS')}: <b>{s['currency']}{s['refer_bonus']}</b>",
                f"🎁 {bfont('DAILY BONUS')}: <b>{s['currency']}{s['daily_bonus']}</b>",
                f"💸 {bfont('MIN WITHDRAW')}: <b>{s['currency']}{s['min_withdraw']}</b>",
            ],
        ),
        reply_markup=main_menu(call.from_user.id),
    )


# ================= USER BUTTONS =================
@bot.message_handler(func=lambda m: m.text == f"💰 {bfont('BALANCE')}")
def on_balance(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return
    save_db(db)

    u = db["users"][str(message.from_user.id)]
    cur = db["settings"]["currency"]
    bot.send_message(
        message.chat.id,
        card(
            f"💼 {bfont('WALLET BALANCE')}",
            [
                f"💰 {bfont('CURRENT BAL')}: <b>{cur}{u['balance']}</b>",
                f"📈 {bfont('TOTAL EARNED')}: <b>{cur}{u['total_earned']}</b>",
                f"👥 {bfont('REFERRALS')}: <b>{u['referrals']}</b>",
            ],
        ),
    )


@bot.message_handler(func=lambda m: m.text == f"🔗 {bfont('REFER & EARN')}")
def on_refer(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return
    save_db(db)

    uid = str(message.from_user.id)
    u = db["users"][uid]
    cur = db["settings"]["currency"]
    ref_bonus = db["settings"]["refer_bonus"]
    uname = bot.get_me().username
    link = f"https://t.me/{uname}?start={uid}"

    bot.send_message(
        message.chat.id,
        card(
            f"🔗 {bfont('REFER & EARN')}",
            [
                f"💵 {bfont('PER REFER')}: <b>{cur}{ref_bonus}</b>",
                f"👥 {bfont('YOUR REFS')}: <b>{u['referrals']}</b>",
                f"🌐 {bfont('YOUR LINK')}:",
                f"<code>{link}</code>",
            ],
        ),
    )


@bot.message_handler(func=lambda m: m.text == f"🎲 {bfont('PLAY & EARN')}")
def on_play_earn(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return
    save_db(db)

    u = db["users"][str(message.from_user.id)]
    cur = db["settings"]["currency"]
    min_bet = db["settings"]["min_bet"]
    mult = db["settings"]["win_multiplier"]

    if u["balance"] < min_bet:
        bot.send_message(
            message.chat.id,
            card(
                f"🎲 {bfont('DICE GAME')}",
                [
                    f"❌ Game khelne ke liye kam se kam <b>{cur}{min_bet}</b> chahiye.",
                    f"💰 {bfont('YOUR BALANCE')}: <b>{cur}{u['balance']}</b>",
                ],
            ),
        )
        return

    user_states[message.from_user.id] = {"step": "game_bet"}
    bot.send_message(
        message.chat.id,
        card(
            f"🎲 {bfont('LUCKY DICE ARENA')}",
            [
                f"💰 {bfont('BALANCE')}: <b>{cur}{u['balance']}</b>",
                f"📌 {bfont('MIN BET')}: <b>{cur}{min_bet}</b>",
                f"🏆 {bfont('WIN ON')}: <b>5</b> {bfont('OR')} <b>6</b> ({mult}x)",
                f"💀 {bfont('LOSE ON')}: <b>1, 2, 3, 4</b>",
                f"✍️ Bet amount (number) bhejein:",
            ],
        ),
    )


@bot.message_handler(func=lambda m: m.text == f"🎁 {bfont('DAILY BONUS')}")
def on_daily(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return

    uid = str(message.from_user.id)
    u = db["users"][uid]
    cur = db["settings"]["currency"]
    bonus = db["settings"]["daily_bonus"]
    now = int(time.time())
    cooldown = 24 * 3600
    elapsed = now - u.get("last_daily", 0)

    if elapsed < cooldown:
        rem = cooldown - elapsed
        hrs = rem // 3600
        mins = (rem % 3600) // 60
        save_db(db)
        bot.send_message(
            message.chat.id,
            card(
                f"⏳ {bfont('ALREADY CLAIMED')}",
                [
                    f"Aaj ka bonus mil chuka hai.",
                    f"🕒 {bfont('NEXT IN')}: <b>{hrs}h {mins}m</b>",
                ],
            ),
        )
        return

    u["last_daily"] = now
    u["balance"] += bonus
    u["total_earned"] += bonus
    save_db(db)

    bot.send_message(
        message.chat.id,
        card(
            f"🎁 {bfont('DAILY BONUS CLAIMED')}",
            [
                f"✨ {bfont('ADDED')}: <b>+{cur}{bonus}</b>",
                f"💰 {bfont('NEW BALANCE')}: <b>{cur}{u['balance']}</b>",
            ],
        ),
    )


@bot.message_handler(func=lambda m: m.text == f"💸 {bfont('WITHDRAW')}")
def on_withdraw_start(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return
    save_db(db)

    u = db["users"][str(message.from_user.id)]
    cur = db["settings"]["currency"]
    min_wd = db["settings"]["min_withdraw"]

    if u["balance"] < min_wd:
        bot.send_message(
            message.chat.id,
            card(
                f"❌ {bfont('LOW BALANCE')}",
                [
                    f"💸 {bfont('MIN WITHDRAW')}: <b>{cur}{min_wd}</b>",
                    f"💰 {bfont('YOUR BALANCE')}: <b>{cur}{u['balance']}</b>",
                ],
            ),
        )
        return

    user_states[message.from_user.id] = {"step": "wd_amount"}
    bot.send_message(
        message.chat.id,
        card(
            f"💸 {bfont('WITHDRAW STEP 1/2')}",
            [
                f"💰 {bfont('AVAILABLE')}: <b>{cur}{u['balance']}</b>",
                f"📌 {bfont('MIN AMOUNT')}: <b>{cur}{min_wd}</b>",
                f"✍️ Kitna amount withdraw karna hai? Sirf number bhejein:",
            ],
        ),
    )


@bot.message_handler(func=lambda m: m.text == f"🏆 {bfont('TOP USERS')}")
def on_top_users(message):
    anim_flash(message.chat.id)
    db = load_db()
    register_user_if_needed(db, message.from_user)
    if not check_access_or_prompt(message.chat.id, message.from_user, db):
        save_db(db)
        return
    save_db(db)

    cur = db["settings"]["currency"]
    ranked = sorted(
        db["users"].items(),
        key=lambda x: (x[1].get("referrals", 0), x[1].get("total_earned", 0)),
        reverse=True,
    )[:10]

    lines = []
    medals = ["🥇", "🥈", "🥉"]
    for i, (_, info) in enumerate(ranked):
        badge = medals[i] if i < 3 else f"<b>#{i+1}</b>"
        lines.append(
            f"{badge} <b>{info.get('name', 'User')}</b> • {info.get('referrals', 0)} refs • <b>{cur}{info.get('total_earned', 0)}</b>"
        )
    if not lines:
        lines.append("Abhi koi data nahi hai.")

    bot.send_message(message.chat.id, card(f"🏆 {bfont('LEADERBOARD')}", lines))


# ================= ADMIN PANEL =================
@bot.message_handler(func=lambda m: m.text == f"🛠 {bfont('ADMIN PANEL')}")
def on_admin_panel(message):
    if not is_admin(message.from_user.id):
        return
    anim_flash(message.chat.id)
    db = load_db()
    s = db["settings"]
    pending_cnt = sum(1 for w in db["withdrawals"].values() if w["status"] == "pending")

    bot.send_message(
        message.chat.id,
        card(
            f"🛠 {bfont('ADMIN CONTROL')}",
            [
                f"👥 {bfont('TOTAL USERS')}: <b>{len(db['users'])}</b>",
                f"📢 {bfont('CHANNELS')}: <b>{len(db['channels'])}</b>",
                f"⏳ {bfont('PENDING WD')}: <b>{pending_cnt}</b>",
                f"🔗 {bfont('REFER AMT')}: <b>{s['currency']}{s['refer_bonus']}</b>",
                f"🎁 {bfont('DAILY AMT')}: <b>{s['currency']}{s['daily_bonus']}</b>",
                f"🎲 {bfont('MIN BET')}: <b>{s['currency']}{s['min_bet']}</b>",
                f"💸 {bfont('MIN WD')}: <b>{s['currency']}{s['min_withdraw']}</b>",
            ],
        ),
        reply_markup=admin_panel_keyboard(),
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("adm_"))
def on_admin_cb(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Admin only!", show_alert=True)
        return

    anim_flash(call.message.chat.id)
    bot.answer_callback_query(call.id)
    db = load_db()
    act = call.data

    if act == "adm_add_ch":
        user_states[call.from_user.id] = {"step": "adm_add_ch"}
        bot.send_message(
            call.message.chat.id,
            card(
                f"➕ {bfont('ADD FORCE CHANNEL')}",
                [
                    f"Channel ka <b>@username</b>, <b>link</b>, ya <b>chat ID</b> bhejein:",
                    f"Ex: <code>@mychannel</code> ya <code>https://t.me/mychannel</code>",
                    f"<i>Note: Bot channel mein Admin hona chahiye.</i>",
                ],
            ),
        )

    elif act == "adm_del_ch":
        user_states[call.from_user.id] = {"step": "adm_del_ch"}
        lines = [f"<code>{i+1}</code>. {ch['title']} (<code>{ch['chat_id']}</code>)" for i, ch in enumerate(db["channels"])]
        if not lines:
            lines = ["Koi channel added nahi hai."]
        lines.append("Hatane wale channel ka <b>number</b> bhejein (Ex: <code>1</code>):")
        bot.send_message(call.message.chat.id, card(f"🗑 {bfont('DELETE CHANNEL')}", lines))

    elif act == "adm_list_ch":
        if not db["channels"]:
            bot.send_message(call.message.chat.id, card(f"📋 {bfont('CHANNELS')}", ["Koi channel set nahi hai."]))
            return
        lines = [
            f"<b>{i+1}.</b> {ch['title']} • <code>{ch['chat_id']}</code>\n🔗 {ch['link']}"
            for i, ch in enumerate(db["channels"])
        ]
        bot.send_message(call.message.chat.id, card(f"📋 {bfont('ACTIVE CHANNELS')}", lines))

    elif act == "adm_set_ref":
        user_states[call.from_user.id] = {"step": "adm_set_ref"}
        bot.send_message(call.message.chat.id, card(f"🔗 {bfont('SET REFER BONUS')}", ["Naya refer amount bhejein:"]))

    elif act == "adm_set_daily":
        user_states[call.from_user.id] = {"step": "adm_set_daily"}
        bot.send_message(call.message.chat.id, card(f"🎁 {bfont('SET DAILY BONUS')}", ["Naya daily bonus bhejein:"]))

    elif act == "adm_set_minwd":
        user_states[call.from_user.id] = {"step": "adm_set_minwd"}
        bot.send_message(call.message.chat.id, card(f"💸 {bfont('SET MIN WITHDRAW')}", ["Naya min withdraw bhejein:"]))

    elif act == "adm_set_minbet":
        user_states[call.from_user.id] = {"step": "adm_set_minbet"}
        bot.send_message(call.message.chat.id, card(f"🎲 {bfont('SET MIN BET')}", ["Naya minimum bet amount bhejein:"]))

    elif act == "adm_edit_bal":
        user_states[call.from_user.id] = {"step": "adm_edit_bal"}
        bot.send_message(
            call.message.chat.id,
            card(
                f"💵 {bfont('EDIT BALANCE')}",
                [
                    f"Format: <code>USER_ID AMOUNT</code>",
                    f"Add: <code>123456 20</code> | Cut: <code>123456 -10</code>",
                ],
            ),
        )

    elif act == "adm_bcast":
        user_states[call.from_user.id] = {"step": "adm_bcast"}
        bot.send_message(call.message.chat.id, card(f"📢 {bfont('BROADCAST')}", ["Broadcast message likhein:"]))


# ================= WITHDRAW APPROVE / REJECT =================
@bot.callback_query_handler(func=lambda c: c.data.startswith(("wd_app_", "wd_rej_")))
def on_wd_decision(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Admin only!", show_alert=True)
        return

    anim_flash(call.message.chat.id)
    db = load_db()
    cur = db["settings"]["currency"]

    if call.data.startswith("wd_app_"):
        wid = call.data.replace("wd_app_", "")
        wd = db["withdrawals"].get(wid)
        if not wd or wd["status"] != "pending":
            bot.answer_callback_query(call.id, "Already processed!", show_alert=True)
            return

        wd["status"] = "approved"
        save_db(db)
        bot.answer_callback_query(call.id, "Approved!")

        try:
            bot.edit_message_text(
                card(
                    f"✅ {bfont('WITHDRAW APPROVED')}",
                    [
                        f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                        f"👤 {bfont('USER')}: <code>{wd['user_id']}</code>",
                        f"💰 {bfont('AMOUNT')}: <b>{cur}{wd['amount']}</b>",
                        f"🏦 {bfont('UPI')}: <code>{wd['upi']}</code>",
                        f"📌 {bfont('STATUS')}: <b>APPROVED ✅</b>",
                    ],
                ),
                call.message.chat.id,
                call.message.message_id,
            )
        except Exception:
            pass

        try:
            bot.send_message(
                int(wd["user_id"]),
                card(
                    f"✅ {bfont('PAYMENT APPROVED')}",
                    [
                        f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                        f"💰 {bfont('AMOUNT')}: <b>{cur}{wd['amount']}</b>",
                        f"🏦 {bfont('UPI')}: <code>{wd['upi']}</code>",
                        f"🎉 Aapka withdraw approve ho gaya hai!",
                    ],
                ),
            )
        except Exception:
            pass

    elif call.data.startswith("wd_rej_"):
        wid = call.data.replace("wd_rej_", "")
        wd = db["withdrawals"].get(wid)
        if not wd or wd["status"] != "pending":
            bot.answer_callback_query(call.id, "Already processed!", show_alert=True)
            return

        wd["status"] = "rejected"
        uid = wd["user_id"]
        if uid in db["users"]:
            db["users"][uid]["balance"] += wd["amount"]
        save_db(db)
        bot.answer_callback_query(call.id, "Rejected & Refunded!")

        try:
            bot.edit_message_text(
                card(
                    f"❌ {bfont('WITHDRAW REJECTED')}",
                    [
                        f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                        f"👤 {bfont('USER')}: <code>{uid}</code>",
                        f"💰 {bfont('AMOUNT')}: <b>{cur}{wd['amount']}</b>",
                        f"🏦 {bfont('UPI')}: <code>{wd['upi']}</code>",
                        f"📌 {bfont('STATUS')}: <b>REJECTED ❌ (REFUNDED)</b>",
                    ],
                ),
                call.message.chat.id,
                call.message.message_id,
            )
        except Exception:
            pass

        try:
            new_bal = db["users"].get(uid, {}).get("balance", 0)
            bot.send_message(
                int(uid),
                card(
                    f"❌ {bfont('WITHDRAW REJECTED')}",
                    [
                        f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                        f"💰 {bfont('REFUNDED')}: <b>+{cur}{wd['amount']}</b>",
                        f"💼 {bfont('NEW BALANCE')}: <b>{cur}{new_bal}</b>",
                        f"⚠️ Withdraw reject hui aur amount wapas refund kar diya gaya hai.",
                    ],
                ),
            )
        except Exception:
            pass


# ================= STATE HANDLER =================
@bot.message_handler(func=lambda m: True)
def on_text_state(message):
    uid = message.from_user.id
    state = user_states.get(uid)
    if not state:
        return

    db = load_db()
    cur = db["settings"]["currency"]
    step = state.get("step")

    # --- DICE GAME BET (REAL TELEGRAM DICE 🎲) ---
    if step == "game_bet":
        user_states.pop(uid, None)
        u = db["users"].get(str(uid))
        min_bet = db["settings"]["min_bet"]
        mult = db["settings"]["win_multiplier"]

        try:
            bet = int(message.text.strip())
        except ValueError:
            anim_flash(message.chat.id)
            bot.send_message(message.chat.id, card(f"❌ {bfont('INVALID')}", ["Sirf number bhejein."]))
            return

        if not u or bet < min_bet or bet > u["balance"]:
            anim_flash(message.chat.id)
            bot.send_message(
                message.chat.id,
                card(
                    f"❌ {bfont('INVALID BET')}",
                    [
                        f"Bet kam se kam <b>{cur}{min_bet}</b> aur balance (<b>{cur}{u['balance'] if u else 0}</b>) ke andar hona chahiye.",
                    ],
                ),
            )
            return

        u["balance"] -= bet
        dice_msg = bot.send_dice(message.chat.id, emoji="🎲")
        dice_val = dice_msg.dice.value
        time.sleep(3.2)  # Wait for Telegram's 🎲 roll animation to finish

        if dice_val in (5, 6):
            prize = bet * mult
            u["balance"] += prize
            u["total_earned"] += prize
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(
                    f"🎉 {bfont('YOU WON!')}",
                    [
                        f"🎲 {bfont('DICE')}: <b>{dice_val}</b> (Win on 5 or 6!)",
                        f"💵 {bfont('BET')}: <b>{cur}{bet}</b>",
                        f"🏆 {bfont('WON')}: <b>+{cur}{prize}</b>",
                        f"💰 {bfont('NEW BALANCE')}: <b>{cur}{u['balance']}</b>",
                    ],
                ),
            )
        else:
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(
                    f"💀 {bfont('YOU LOST')}",
                    [
                        f"🎲 {bfont('DICE')}: <b>{dice_val}</b> (Lose on 1–4)",
                        f"💸 {bfont('LOST BET')}: <b>-{cur}{bet}</b>",
                        f"💰 {bfont('NEW BALANCE')}: <b>{cur}{u['balance']}</b>",
                    ],
                ),
            )
        return

    anim_flash(message.chat.id)

    # --- USER STEP 1: WITHDRAW AMOUNT ---
    if step == "wd_amount":
        user_states.pop(uid, None)
        u = db["users"].get(str(uid))
        min_wd = db["settings"]["min_withdraw"]
        try:
            amt = int(message.text.strip())
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('INVALID')}", ["Sirf number bhejein."]))
            return

        if not u or amt < min_wd or amt > u["balance"]:
            bot.send_message(
                message.chat.id,
                card(
                    f"❌ {bfont('INVALID AMOUNT')}",
                    [
                        f"Amount kam se kam <b>{cur}{min_wd}</b> aur balance (<b>{cur}{u['balance'] if u else 0}</b>) ke andar hona chahiye.",
                    ],
                ),
            )
            return

        user_states[uid] = {"step": "wd_upi", "amount": amt}
        bot.send_message(
            message.chat.id,
            card(
                f"🏦 {bfont('WITHDRAW STEP 2/2')}",
                [
                    f"💰 {bfont('AMOUNT')}: <b>{cur}{amt}</b>",
                    f"✍️ Ab apni <b>UPI ID</b> bhejein (Ex: <code>name@upi</code>):",
                ],
            ),
        )
        return

    # --- USER STEP 2: WITHDRAW UPI ---
    if step == "wd_upi":
        amt = state.get("amount", 0)
        user_states.pop(uid, None)
        upi = message.text.strip()
        u = db["users"].get(str(uid))

        if len(upi) < 4 or "@" not in upi:
            bot.send_message(
                message.chat.id,
                card(f"❌ {bfont('INVALID UPI')}", ["Valid UPI ID bhejein (Ex: <code>user@paytm</code>)."]),
            )
            return

        if not u or u["balance"] < amt:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Balance insufficient hai."]))
            return

        u["balance"] -= amt
        db["w_counter"] += 1
        wid = str(db["w_counter"])
        db["withdrawals"][wid] = {
            "id": wid,
            "user_id": str(uid),
            "name": u.get("name", "User"),
            "amount": amt,
            "upi": upi,
            "status": "pending",
        }
        save_db(db)

        bot.send_message(
            message.chat.id,
            card(
                f"⏳ {bfont('WITHDRAW PENDING')}",
                [
                    f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                    f"💰 {bfont('AMOUNT')}: <b>{cur}{amt}</b>",
                    f"🏦 {bfont('UPI')}: <code>{upi}</code>",
                    f"💼 {bfont('NEW BAL')}: <b>{cur}{u['balance']}</b>",
                    f"📌 {bfont('STATUS')}: <b>PENDING ⏳</b>",
                ],
            ),
        )

        try:
            bot.send_message(
                ADMIN_ID,
                card(
                    f"💸 {bfont('NEW WITHDRAW REQ')}",
                    [
                        f"🆔 {bfont('REQ ID')}: <code>#{wid}</code>",
                        f"👤 {bfont('USER')}: <b>{u.get('name', 'User')}</b> (<code>{uid}</code>)",
                        f"💰 {bfont('AMOUNT')}: <b>{cur}{amt}</b>",
                        f"🏦 {bfont('UPI')}: <code>{upi}</code>",
                        f"📌 {bfont('STATUS')}: <b>PENDING ⏳</b>",
                    ],
                ),
                reply_markup=withdraw_admin_keyboard(wid),
            )
        except Exception:
            pass
        return

    # --- ADMIN STATES ---
    if not is_admin(uid):
        return

    user_states.pop(uid, None)

    if step == "adm_add_ch":
        ch_data = parse_channel_input(message.text)
        if not ch_data:
            bot.send_message(
                message.chat.id,
                card(f"❌ {bfont('INVALID')}", ["Valid @username, link, ya chat ID bhejein."]),
            )
            return
        db["channels"].append(ch_data)
        save_db(db)
        bot.send_message(
            message.chat.id,
            card(
                f"✅ {bfont('CHANNEL ADDED')}",
                [
                    f"📢 {ch_data['title']}",
                    f"🆔 <code>{ch_data['chat_id']}</code>",
                    f"🔗 {ch_data['link']}",
                ],
            ),
        )

    elif step == "adm_del_ch":
        try:
            idx = int(message.text.strip()) - 1
            removed = db["channels"].pop(idx)
            save_db(db)
            bot.send_message(message.chat.id, card(f"🗑 {bfont('CHANNEL REMOVED')}", [f"📢 {removed['title']}"]))
        except Exception:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Galat number tha."]))

    elif step == "adm_set_ref":
        try:
            db["settings"]["refer_bonus"] = max(0, int(message.text.strip()))
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(f"✅ {bfont('REFER UPDATED')}", [f"New Refer Bonus: <b>{cur}{db['settings']['refer_bonus']}</b>"]),
            )
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Number bhejein."]))

    elif step == "adm_set_daily":
        try:
            db["settings"]["daily_bonus"] = max(0, int(message.text.strip()))
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(f"✅ {bfont('DAILY UPDATED')}", [f"New Daily Bonus: <b>{cur}{db['settings']['daily_bonus']}</b>"]),
            )
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Number bhejein."]))

    elif step == "adm_set_minwd":
        try:
            db["settings"]["min_withdraw"] = max(1, int(message.text.strip()))
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(f"✅ {bfont('MIN WD UPDATED')}", [f"New Min Withdraw: <b>{cur}{db['settings']['min_withdraw']}</b>"]),
            )
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Number bhejein."]))

    elif step == "adm_set_minbet":
        try:
            db["settings"]["min_bet"] = max(1, int(message.text.strip()))
            save_db(db)
            bot.send_message(
                message.chat.id,
                card(f"✅ {bfont('MIN BET UPDATED')}", [f"New Min Bet: <b>{cur}{db['settings']['min_bet']}</b>"]),
            )
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Number bhejein."]))

    elif step == "adm_edit_bal":
        parts = message.text.strip().split()
        if len(parts) != 2 or parts[0] not in db["users"]:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Valid <code>USER_ID AMOUNT</code> bhejein."]))
            return
        try:
            amt = int(parts[1])
        except ValueError:
            bot.send_message(message.chat.id, card(f"❌ {bfont('ERROR')}", ["Amount number hona chahiye."]))
            return
        tuid = parts[0]
        db["users"][tuid]["balance"] = max(0, db["users"][tuid]["balance"] + amt)
        if amt > 0:
            db["users"][tuid]["total_earned"] += amt
        save_db(db)
        bot.send_message(
            message.chat.id,
            card(
                f"✅ {bfont('BALANCE UPDATED')}",
                [f"👤 User: <code>{tuid}</code>", f"💰 New Bal: <b>{cur}{db['users'][tuid]['balance']}</b>"],
            ),
        )

    elif step == "adm_bcast":
        sent, failed = 0, 0
        for tuid in db["users"].keys():
            try:
                bot.send_message(int(tuid), message.text)
                sent += 1
            except Exception:
                failed += 1
        bot.send_message(
            message.chat.id,
            card(f"📢 {bfont('BROADCAST DONE')}", [f"✅ Sent: <b>{sent}</b>", f"❌ Failed: <b>{failed}</b>"]),
        )


if __name__ == "__main__":
    print("CYBER REFER & EARN BOT RUNNING...")
    bot.infinity_polling(skip_pending=True)
