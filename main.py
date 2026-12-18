# -*- coding: utf-8 -*-
import asyncio
import re
from datetime import datetime

from aiohttp import web
from vkbottle.bot import Bot, Message
from vkbottle import Keyboard, KeyboardButtonColor, Text

from config import BOT_TOKEN, GROUP_ID, ADMIN_ID, KITCHEN_ID, PORT
from database import (
    init_db, add_hall, get_halls, delete_hall,
    add_table, get_tables, delete_table,
    add_dish, get_dishes, get_categories, delete_dish,
    is_table_free, create_booking, get_bookings_by_date,
    get_all_active_bookings, get_user_bookings, cancel_booking,
    update_kitchen_status, get_booking,
    get_lang, set_lang,
)
from keyboards import main_menu, admin_menu, back_menu, preorder_menu, lang_menu
from locales import T, B, LANG_NAMES, NO_WORDS

bot = Bot(token=BOT_TOKEN)
init_db()

state = {}

# /start ni har tilda taniy olamiz
START_TEXTS = {"/start", "start", "начать", "boshlash", "boshlash".capitalize()}
LANG_REVERSE = {name: code for code, name in LANG_NAMES.items()}

# Oddiy tugmalar: matn -> kalit (barcha tillar uchun)
TEXT_TO_KEY = {}
for _key, _langs in B.items():
    for _lang, _txt in _langs.items():
        if "{" not in _txt:
            TEXT_TO_KEY[_txt] = _key

ACTIONS = {}

STATUS_KEYS = ("new", "cooking", "ready", "served")


def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


def tr(uid, key, **kw):
    lang = get_lang(uid)
    s = T.get(lang, T["uz"]).get(key) or T["uz"].get(key, "")
    return s.format(**kw) if kw else s


def bt(lang, key, **kw):
    s = B[key].get(lang) or B[key]["uz"]
    return s.format(**kw) if kw else s


def status_label(uid, s):
    return tr(uid, "st_" + s) if s in STATUS_KEYS else s


# ==================== XABARNOMALAR ====================
async def notify_new_booking(st, bid, preorder):
    try:
        await bot.api.messages.send(
            peer_id=ADMIN_ID,
            random_id=0,
            message=tr(
                ADMIN_ID, "notify_admin",
                id=bid, name=st["user_name"], phone=st["phone"],
                date=st["date"], time=st["time_start"],
                dur=st["duration"], hour=tr(ADMIN_ID, "hour"),
                preorder=preorder or "—",
            ),
        )
    except Exception as e:
        print("Admin xabar xatosi:", e)

    if preorder and KITCHEN_ID and KITCHEN_ID != ADMIN_ID:
        try:
            await bot.api.messages.send(
                peer_id=KITCHEN_ID,
                random_id=0,
                message=tr(
                    KITCHEN_ID, "notify_kitchen",
                    id=bid, date=st["date"], time=st["time_start"],
                    preorder=preorder,
                ),
            )
        except Exception as e:
            print("Oshxona xabar xatosi:", e)


async def finalize_booking(message, st, preorder):
    uid = message.from_id
    bid = create_booking(
        table_id=st["table_id"], user_id=uid,
        user_name=st["user_name"], phone=st["phone"],
        date=st["date"], time_start=st["time_start"],
        duration=st["duration"], preorder=preorder,
    )
    state.pop(uid, None)
    await message.answer(
        tr(uid, "booking_created",
           id=bid, name=st["user_name"], phone=st["phone"],
           date=st["date"], time=st["time_start"],
           dur=st["duration"], hour=tr(uid, "hour"),
           preorder=preorder or "—"),
        keyboard=main_menu(get_lang(uid), is_admin(uid)),
    )
    await notify_new_booking(st, bid, preorder)


async def show_hall_tables(message, uid, lang, hall):
    tables = get_tables(hall["id"])
    text = tr(uid, "hall_tables_header", name=hall["name"])
    if tables:
        for t in tables:
            text += f"№{t['id']} — {t['name']} ({t['seats']} {tr(uid, 'people')})\n"
    else:
        text += tr(uid, "empty") + "\n"

    kb = Keyboard(one_time=True)
    kb.add(Text(bt(lang, "add_table")), color=KeyboardButtonColor.POSITIVE)
    kb.row()
    for t in tables:
        kb.add(Text(bt(lang, "del_table_btn", id=t["id"], name=t["name"])),
               color=KeyboardButtonColor.NEGATIVE)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)

    state[uid] = {"step": "hall_tables_ctx", "hall_id": hall["id"]}
    await message.answer(text, keyboard=kb.get_json())


# ==================== ACTION FUNKSIYALARI ====================
async def act_book(message, lang):
    uid = message.from_id
    state.pop(uid, None)
    halls = get_halls()
    if not halls:
        await message.answer(tr(uid, "no_halls"))
        return
    kb = Keyboard(one_time=True)
    for h in halls:
        kb.add(Text(f"🏢 {h['name']}"), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(tr(uid, "choose_hall"), keyboard=kb.get_json())


async def act_my_bookings(message, lang):
    uid = message.from_id
    state.pop(uid, None)
    rows = get_user_bookings(uid)
    if not rows:
        await message.answer(tr(uid, "no_bookings"))
        return

    text = tr(uid, "my_bookings_header")
    for b in rows:
        text += (
            f"№{b['id']} | {b['hall_name']} / {b['table_name']}\n"
            f"📅 {b['date']} 🕒 {b['time_start']} ({b['duration']} {tr(uid, 'hour')})\n"
            f"🍽 {b['preorder'] or '—'}\n\n"
        )

    kb = Keyboard(one_time=True)
    for b in rows:
        kb.add(Text(bt(lang, "cancel_btn", id=b["id"])), color=KeyboardButtonColor.NEGATIVE)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(text, keyboard=kb.get_json())


async def act_free_tables(message, lang):
    uid = message.from_id
    state.pop(uid, None)
    today = datetime.now().strftime("%Y-%m-%d")
    all_tables = get_tables()
    if not all_tables:
        await message.answer(tr(uid, "no_tables"))
        return

    booked = {b["table_id"] for b in get_bookings_by_date(today)}
    text = tr(uid, "free_header", date=today)
    for t in all_tables:
        status = tr(uid, "busy") if t["id"] in booked else tr(uid, "free")
        text += f"{status} | 🪑 {t['name']} ({t['seats']} {tr(uid, 'people')})\n"

    await message.answer(text)


async def act_admin_panel(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        await message.answer(tr(uid, "no_rights"))
        return
    state.pop(uid, None)
    await message.answer(tr(uid, "admin_title"), keyboard=admin_menu(lang))


async def act_halls(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state.pop(uid, None)
    halls = get_halls()
    text = tr(uid, "halls_list")
    if halls:
        for h in halls:
            text += f"№{h['id']} — {h['name']}\n"
    else:
        text += tr(uid, "empty") + "\n"

    kb = Keyboard(one_time=True)
    kb.add(Text(bt(lang, "add_hall")), color=KeyboardButtonColor.POSITIVE)
    kb.row()
    for h in halls:
        kb.add(Text(bt(lang, "del_hall_btn", id=h["id"], name=h["name"])),
               color=KeyboardButtonColor.NEGATIVE)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(text, keyboard=kb.get_json())


async def act_add_hall(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state[uid] = {"step": "add_hall"}
    await message.answer(tr(uid, "add_hall_prompt"))


async def act_tables(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state.pop(uid, None)
    halls = get_halls()
    if not halls:
        await message.answer(tr(uid, "halls_first"), keyboard=admin_menu(lang))
        return

    kb = Keyboard(one_time=True)
    for h in halls:
        kb.add(Text(f"🏛 {h['name']}"), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(tr(uid, "which_hall"), keyboard=kb.get_json())


async def act_add_table(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    st = state.get(uid, {})
    hall_id = st.get("hall_id")
    if not hall_id:
        await message.answer(tr(uid, "choose_hall"), keyboard=admin_menu(lang))
        return
    st["step"] = "add_table"
    state[uid] = st
    await message.answer(tr(uid, "add_table_prompt"))


async def act_menu(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state.pop(uid, None)
    dishes = get_dishes()
    if not dishes:
        text = tr(uid, "menu_empty")
    else:
        text = tr(uid, "menu_header")
        current_cat = None
        for d in dishes:
            if d["category"] != current_cat:
                current_cat = d["category"]
                text += f"\n📌 {current_cat}:\n"
            price_str = f" — {d['price']}" if d["price"] else ""
            text += f"  • {d['name']}{price_str}\n"

    kb = Keyboard(one_time=True)
    kb.add(Text(bt(lang, "add_dish")), color=KeyboardButtonColor.POSITIVE)
    kb.row()
    for d in dishes:
        kb.add(Text(bt(lang, "del_dish_btn", id=d["id"], name=d["name"])),
               color=KeyboardButtonColor.NEGATIVE)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(text, keyboard=kb.get_json())


async def act_add_dish(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state[uid] = {"step": "add_dish"}
    await message.answer(tr(uid, "add_dish_prompt"))


async def act_today(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state.pop(uid, None)
    today = datetime.now().strftime("%Y-%m-%d")
    rows = get_bookings_by_date(today)

    if not rows:
        await message.answer(tr(uid, "no_bookings_today", date=today))
        return

    text = tr(uid, "today_header", date=today)
    for b in rows:
        text += (
            f"№{b['id']} | {b['hall_name']} / {b['table_name']}\n"
            f"👤 {b['user_name']} | 📞 {b['phone']}\n"
            f"🕒 {b['time_start']} ({b['duration']} {tr(uid, 'hour')})\n"
            f"🍽 {b['preorder'] or '—'}\n"
            f"{tr(uid, 'status_label')}: {status_label(uid, b['kitchen_status'])}\n\n"
        )
    await message.answer(text)


async def act_kitchen(message, lang):
    uid = message.from_id
    if not is_admin(uid):
        return
    state.pop(uid, None)
    rows = get_all_active_bookings()
    if not rows:
        await message.answer(tr(uid, "no_orders"), keyboard=admin_menu(lang))
        return

    text = tr(uid, "kitchen_header")
    for b in rows:
        text += (
            f"№{b['id']} | {b['date']} {b['time_start']}\n"
            f"🪑 {b['hall_name']} / {b['table_name']}\n"
            f"🍽 {b['preorder'] or '—'}\n"
            f"{tr(uid, 'status_label')}: {status_label(uid, b['kitchen_status'])}\n\n"
        )

    kb = Keyboard(one_time=True)
    for b in rows[:10]:
        kb.add(Text(bt(lang, "status_change_btn", id=b["id"])), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    await message.answer(text, keyboard=kb.get_json())


async def act_confirm(message, lang):
    uid = message.from_id
    st = state.get(uid)
    if not st or st.get("step") != "choose_preorder_buttons":
        return
    preorder = ", ".join(
        f"{n} x{c}" if c > 1 else n
        for n, c in st.get("cart", {}).items()
    )
    await finalize_booking(message, st, preorder)


async def act_clear(message, lang):
    uid = message.from_id
    st = state.get(uid)
    if not st or st.get("step") != "choose_preorder_buttons":
        return
    st["cart"] = {}
    state[uid] = st
    await message.answer(tr(uid, "cart_cleared"), keyboard=preorder_menu(get_dishes(), lang))


async def act_skip(message, lang):
    uid = message.from_id
    st = state.get(uid)
    if not st or st.get("step") != "choose_preorder_buttons":
        return
    await finalize_booking(message, st, "")


async def act_back(message, lang):
    uid = message.from_id
    state.pop(uid, None)
    await message.answer(
        tr(uid, "back_msg"),
        keyboard=admin_menu(lang) if is_admin(uid) else main_menu(lang, is_admin(uid)),
    )


ACTIONS = {
    "book": act_book,
    "my_bookings": act_my_bookings,
    "free_tables": act_free_tables,
    "admin_panel": act_admin_panel,
    "halls": act_halls,
    "add_hall": act_add_hall,
    "tables": act_tables,
    "add_table": act_add_table,
    "menu": act_menu,
    "add_dish": act_add_dish,
    "today_bookings": act_today,
    "kitchen": act_kitchen,
    "confirm": act_confirm,
    "clear": act_clear,
    "skip": act_skip,
    "back": act_back,
}


# ==================== UNIVERSAL HANDLER ====================
@bot.on.message()
async def universal_handler(message: Message):
    uid = message.from_id
    text = (message.text or "").strip()
    if not text:
        return

    st = state.get(uid)

    # 1. /start — har doim til tanlash
    if text.lower() in START_TEXTS:
        state.pop(uid, None)
        await message.answer(tr(uid, "choose_language"), keyboard=lang_menu())
        return

    # 2. Til tanlash
    lang_code = LANG_REVERSE.get(text)
    if lang_code:
        set_lang(uid, lang_code)
        state.pop(uid, None)
        await message.answer(
            tr(uid, "language_saved") + "\n\n" + tr(uid, "start_text"),
            keyboard=main_menu(lang_code, is_admin(uid)),
        )
        return

    lang = get_lang(uid)

    # 3. Savatga qo'shish (preorder tanlash bosqichida)
    if st and st.get("step") == "choose_preorder_buttons" and text.startswith("➕ "):
        item = text[2:].strip()
        parts = item.split()
        if parts and parts[-1].isdigit():
            name = " ".join(parts[:-1]).strip()
        else:
            name = item

        cart = st.get("cart", {})
        cart[name] = cart.get(name, 0) + 1
        st["cart"] = cart
        state[uid] = st

        summary = ", ".join(f"{n} x{c}" if c > 1 else n for n, c in cart.items())
        await message.answer(
            tr(uid, "added_to_cart", name=name, summary=summary),
            keyboard=preorder_menu(get_dishes(), lang),
        )
        return

    # 4. Oddiy tugmalar (har qanday tilda)
    key = TEXT_TO_KEY.get(text)
    if key:
        await ACTIONS[key](message, lang)
        return

    # 5. Dinamik tugmalar
    # Bronni bekor qilish
    m = re.match(r"^❌\s*№(\d+)\s+\S+", text)
    if m:
        bid = int(m.group(1))
        b = get_booking(bid)
        if not b or b["user_id"] != uid:
            await message.answer(tr(uid, "not_your_booking"))
            return
        cancel_booking(bid)
        await message.answer(
            tr(uid, "booking_cancelled", id=bid),
            keyboard=main_menu(lang, is_admin(uid)),
        )
        return

    # Zal o'chirish
    m = re.match(r"^🗑\s*(?:Zal|Зал|Hall)\s+(\d+)\s*-\s*(.+)$", text)
    if m and is_admin(uid):
        delete_hall(int(m.group(1)))
        await message.answer(tr(uid, "hall_deleted", name=m.group(2).strip()),
                             keyboard=admin_menu(lang))
        return

    # Stol o'chirish
    m = re.match(r"^🗑\s*(?:Stol|Стол|Table)\s+(\d+)\s*-\s*(.+)$", text)
    if m and is_admin(uid):
        delete_table(int(m.group(1)))
        await message.answer(tr(uid, "table_deleted", name=m.group(2).strip()),
                             keyboard=admin_menu(lang))
        return

    # Taom o'chirish
    m = re.match(r"^🗑\s*(\d+)\s*-\s*(.+)$", text)
    if m and is_admin(uid):
        delete_dish(int(m.group(1)))
        await message.answer(tr(uid, "dish_deleted", name=m.group(2).strip()),
                             keyboard=admin_menu(lang))
        return

    # Oshxona: bron holatini o'zgartirish (taklif)
    m = re.match(r"^🔄\s*№(\d+)\s+\S+$", text)
    if m and is_admin(uid):
        bid = int(m.group(1))
        b = get_booking(bid)
        if not b:
            await message.answer(tr(uid, "booking_not_found"))
            return
        kb = Keyboard(one_time=True)
        emoji_map = {"cooking": "👨‍🍳", "ready": "✅", "served": "🍽"}
        for skey, color in (
            ("cooking", KeyboardButtonColor.PRIMARY),
            ("ready", KeyboardButtonColor.POSITIVE),
            ("served", KeyboardButtonColor.SECONDARY),
        ):
            kb.add(Text(f"{emoji_map[skey]} №{bid} {tr(uid, 'w_' + skey)}"), color=color)
            kb.row()
        kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
        await message.answer(tr(uid, "choose_new_status", id=bid), keyboard=kb.get_json())
        return

    # Oshxona: holatni belgilash
    m = re.match(r"^(?:👨‍🍳|✅|🍽)\s*№(\d+)\s+(.+)$", text)
    if m and is_admin(uid):
        bid, word = int(m.group(1)), m.group(2).strip()
        for skey in ("cooking", "ready", "served"):
            if word == tr(uid, "w_" + skey):
                update_kitchen_status(bid, skey)
                await message.answer(
                    tr(uid, "status_updated", id=bid, word=tr(uid, "w_" + skey)),
                    keyboard=admin_menu(lang),
                )
                return

    # Bron jarayonida zal tanlash
    if text.startswith("🏢 ") and not st:
        hall_name = text[2:].strip()
        hall = next((h for h in get_halls() if h["name"] == hall_name), None)
        if hall:
            tables = get_tables(hall["id"])
            if not tables:
                await message.answer(tr(uid, "no_tables_in_hall"))
                return
            kb = Keyboard(one_time=True)
            for t in tables:
                kb.add(Text(f"🪑 {t['name']} ({t['seats']})"), color=KeyboardButtonColor.PRIMARY)
                kb.row()
            kb.add(Text(bt(lang, "back")), color=KeyboardButtonColor.SECONDARY)
            state[uid] = {"step": "choose_table", "hall_id": hall["id"]}
            await message.answer(tr(uid, "choose_table"), keyboard=kb.get_json())
            return

    # Admin: zal stollarini ko'rish
    if is_admin(uid) and text.startswith("🏛 "):
        hall_name = text[2:].strip()
        hall = next((h for h in get_halls() if h["name"] == hall_name), None)
        if hall:
            await show_hall_tables(message, uid, lang, hall)
            return

    # Bron jarayonida stol tanlash
    m = re.match(r"^🪑\s+(.+?)\s*\((\d+)\)$", text)
    if m and st and st.get("step") == "choose_table":
        tname = m.group(1).strip()
        tables = get_tables(st.get("hall_id"))
        table = next((t for t in tables if t["name"] == tname), None)
        if table:
            state[uid] = {"step": "choose_date", "table_id": table["id"]}
            await message.answer(tr(uid, "enter_date"))
            return

    # 6. State bosqichlari
    if not st:
        await message.answer(tr(uid, "fallback"), keyboard=main_menu(lang, is_admin(uid)))
        return

    step = st["step"]

    try:
        if step == "choose_date":
            datetime.strptime(text, "%Y-%m-%d")
            st["date"] = text
            st["step"] = "choose_time"
            state[uid] = st
            await message.answer(tr(uid, "enter_time"))
            return

        if step == "choose_time":
            datetime.strptime(text, "%H:%M")
            st["time_start"] = text
            st["step"] = "choose_duration"
            state[uid] = st
            await message.answer(tr(uid, "enter_duration"))
            return

        if step == "choose_duration":
            dur = int(text)
            if dur < 1 or dur > 8:
                raise ValueError
            st["duration"] = dur

            if not is_table_free(st["table_id"], st["date"], st["time_start"], dur):
                state.pop(uid, None)
                await message.answer(tr(uid, "table_busy"), keyboard=back_menu(lang))
                return

            st["step"] = "choose_name"
            state[uid] = st
            await message.answer(tr(uid, "enter_name"))
            return

        if step == "choose_name":
            st["user_name"] = text
            st["step"] = "choose_phone"
            state[uid] = st
            await message.answer(tr(uid, "enter_phone"))
            return

        if step == "choose_phone":
            st["phone"] = text
            st["cart"] = {}

            dishes = get_dishes()
            if dishes:
                st["step"] = "choose_preorder_buttons"
                state[uid] = st
                menu_list = ""
                for d in dishes:
                    price_str = f" — {d['price']}" if d["price"] else ""
                    menu_list += f"• {d['name']}{price_str}\n"
                await message.answer(
                    tr(uid, "preorder_intro", menu=menu_list),
                    keyboard=preorder_menu(dishes, lang),
                )
            else:
                st["step"] = "choose_preorder"
                state[uid] = st
                await message.answer(tr(uid, "preorder_ask"))
            return

        if step == "choose_preorder":
            preorder = text
            if preorder.lower() in NO_WORDS:
                preorder = ""
            await finalize_booking(message, st, preorder)
            return

        if step == "add_hall":
            name = text
            add_hall(name)
            state.pop(uid, None)
            await message.answer(tr(uid, "hall_added", name=name), keyboard=admin_menu(lang))
            return

        if step == "add_table":
            if text == bt(lang, "back"):
                state.pop(uid, None)
                await message.answer(tr(uid, "cancelled"), keyboard=admin_menu(lang))
                return

            parts = text.replace(",", " ").split()
            if len(parts) < 2:
                await message.answer(tr(uid, "bad_format"))
                return

            if parts[0].isdigit():
                name = tr(uid, "default_table_name", n=parts[0])
                try:
                    seats = int(parts[1])
                except ValueError:
                    await message.answer(tr(uid, "bad_seats"))
                    return
            else:
                try:
                    seats = int(parts[-1])
                    name = " ".join(parts[:-1]).strip()
                except ValueError:
                    await message.answer(tr(uid, "bad_format"))
                    return

            add_table(st["hall_id"], name, seats)
            hall_name = next((h["name"] for h in get_halls() if h["id"] == st["hall_id"]), "")
            state.pop(uid, None)
            await message.answer(
                tr(uid, "table_added", name=name, seats=seats, hall=hall_name),
                keyboard=admin_menu(lang),
            )
            return

        if step == "add_dish":
            raw = text

            # "Turkum | Nom Narxi" formati (agar | bo'lsa)
            if "|" in raw:
                parts = [p.strip() for p in raw.split("|")]
                if len(parts) >= 2:
                    category = parts[0]
                    rest = " ".join(parts[1:]).strip()
                    toks = rest.split()
                    if toks and toks[-1].isdigit():
                        price = toks[-1]
                        name = " ".join(toks[:-1]).strip() or rest
                    else:
                        price = ""
                        name = rest
                    add_dish(name, price, category)
                    state.pop(uid, None)
                    await message.answer(
                        tr(uid, "dish_added", name=name, category=category),
                        keyboard=admin_menu(lang),
                    )
                    return
                else:
                    await message.answer(tr(uid, "bad_input"))
                    return

            # Oddiy "Mastava 15000" yoki "Choy 500"
            toks = raw.split()
            if len(toks) == 0:
                await message.answer(tr(uid, "empty_input"))
                return

            if toks[-1].isdigit():
                price = toks[-1]
                name = " ".join(toks[:-1]).strip()
                if not name:
                    name = raw
            else:
                price = ""
                name = raw

            add_dish(name, price, tr(uid, "def_category"))
            state.pop(uid, None)
            await message.answer(
                tr(uid, "dish_added", name=name, category=tr(uid, "def_category")),
                keyboard=admin_menu(lang),
            )
            return

    except ValueError:
        if step == "choose_date":
            await message.answer(tr(uid, "bad_date"))
        elif step == "choose_time":
            await message.answer(tr(uid, "bad_time"))


# ==================== RENDER: WEB SERVER + POLLING ====================
async def health(request):
    return web.Response(text="Bot is running ✅")


async def run_web_server():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"Web server ishlayapti: http://0.0.0.0:{PORT}")


async def run_bot_polling():
    while True:
        try:
            await bot.run_polling()
        except Exception as e:
            print("Polling xatosi, 5 soniyadan keyin qayta urinaman:", e)
            await asyncio.sleep(5)


async def main():
    asyncio.create_task(run_bot_polling())
    await run_web_server()
    await asyncio.Event().wait()  # cheksiz ishlash


if __name__ == "__main__":
    print("Bot ishga tushdi...")
    asyncio.run(main())
