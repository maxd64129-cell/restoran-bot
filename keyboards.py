# -*- coding: utf-8 -*-
from vkbottle import Keyboard, KeyboardButtonColor, Text

from locales import B, LANG_NAMES


def _b(lang, key, **kw):
    s = B[key].get(lang) or B[key]["uz"]
    return s.format(**kw) if kw else s


def lang_menu():
    kb = Keyboard(one_time=True)
    for name in LANG_NAMES.values():
        kb.add(Text(name), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    return kb.get_json()


def main_menu(lang: str, is_admin: bool = False):
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text(_b(lang, "book")), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text(_b(lang, "my_bookings")), color=KeyboardButtonColor.SECONDARY)
    kb.row()
    kb.add(Text(_b(lang, "free_tables")), color=KeyboardButtonColor.POSITIVE)
    if is_admin:
        kb.add(Text(_b(lang, "admin_panel")), color=KeyboardButtonColor.NEGATIVE)
    return kb.get_json()


def admin_menu(lang: str):
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text(_b(lang, "halls")), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text(_b(lang, "tables")), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text(_b(lang, "menu")), color=KeyboardButtonColor.POSITIVE)
    kb.add(Text(_b(lang, "kitchen")), color=KeyboardButtonColor.POSITIVE)
    kb.row()
    kb.add(Text(_b(lang, "today_bookings")), color=KeyboardButtonColor.SECONDARY)
    kb.row()
    kb.add(Text(_b(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    return kb.get_json()


def back_menu(lang: str):
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text(_b(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    return kb.get_json()


def preorder_menu(dishes, lang: str):
    # Har bir taom alohida qatorda tugma bo'lib chiqadi.
    # Tugma matni: "➕ Mastava 15000"
    kb = Keyboard(one_time=False, inline=False)

    for d in dishes:
        price = f" {d['price']}" if d["price"] else ""
        kb.add(
            Text(f"➕ {d['name']}{price}"),
            color=KeyboardButtonColor.PRIMARY,
        )
        kb.row()

    kb.add(Text(_b(lang, "confirm")), color=KeyboardButtonColor.POSITIVE)
    kb.add(Text(_b(lang, "clear")), color=KeyboardButtonColor.SECONDARY)
    kb.row()
    kb.add(Text(_b(lang, "skip")), color=KeyboardButtonColor.SECONDARY)
    kb.row()
    kb.add(Text(_b(lang, "back")), color=KeyboardButtonColor.SECONDARY)
    return kb.get_json()
