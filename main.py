import os
import json
import time
import asyncio
import logging
from aiohttp import web
from telethon import TelegramClient, events
from telethon.sessions import StringSession

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DATA_FILE = "data.json"
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
STRING_SESSION = os.environ.get("STRING_SESSION", "")
ENV_SOURCE_CHANNEL = os.environ.get("SOURCE_CHANNEL", "")

# Dublikat javobdan himoya
replied_posts = set()
# Lichkada 24 soatda 1 odamga 1 marta javob berish uchun
replied_users = {}

def load_data():
    with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

client = TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH)

# --- SAVED MESSAGES ORQALI BOSHQARUV ---
# Promokod bo'yicha saqlash (rasmga REPLY qilib yozing):
#   /set linebet havo 1916056909
#   /set linebet qulaylik 1914006651
#   /set linebet motor 1918889999
# Yoki oddiy (promokodsiz):
#   /set linebet 1916056909
@client.on(events.NewMessage(chats="me"))
async def admin_commands(event):
    text = (event.raw_text or "").strip()
    cmds = ("/set", "/update", "/status", "/wait", "/delay", "/autoreply", "/autoreplytext")
    if not any(text.startswith(cmd) for cmd in cmds):
        return

    data = load_data()

    if text.startswith("/status"):
        wait_c = data.get("wait_comments", 10)
        delay_s = data.get("delay_seconds", 10)
        ar_on = "✅ YOQILGAN" if data.get("autoreply_enabled", False) else "❌ O'CHIQ"
        ar_text = data.get("autoreply_text", "Salom! Hozir bandman, tez orada javob beraman.")
        lines = [
            "📊 **Joriy holat:**",
            f"⏳ Kutish: **{wait_c} ta odam** | Sekund: **{delay_s}s**",
            f"💬 Lichka avto-javob: **{ar_on}**",
            f"📝 Matn: `{ar_text}`\n"
        ]
        for k, v in data["apps"].items():
            promos = v.get("promos", {})
            if promos:
                p_list = []
                for pk, pv in promos.items():
                    has_img = "✅" if pv.get("photo_msg_id") else "❌"
                    p_list.append(f"`{pk}`:{pv.get('login', '-')}{has_img}")
                lines.append(f"- **{k}**: " + " | ".join(p_list))
            else:
                has_img = "✅ rasm bor" if v.get("photo_msg_id") else "❌ rasm yo'q"
                lines.append(f"- **{k}**: `{v.get('login', '-')}` ({has_img})")
        await event.reply("\n".join(lines))
        return

    if text.startswith("/autoreplytext"):
        new_text = text[len("/autoreplytext"):].strip()
        if not new_text:
            await event.reply("ℹ️ Format: `/autoreplytext Salom! Hozir bandman, tez orada javob beraman.`")
            return
        data["autoreply_text"] = new_text
        save_data(data)
        await event.reply(f"✅ Avto-javob matni yangilandi:\n`{new_text}`")
        return

    if text.startswith("/autoreply"):
        parts = text.split()
        if len(parts) < 2 or parts[1].lower() not in ("on", "off"):
            await event.reply("ℹ️ Format: `/autoreply on` yoki `/autoreply off`")
            return
        enabled = parts[1].lower() == "on"
        data["autoreply_enabled"] = enabled
        save_data(data)
        holat = "✅ YOQILDI" if enabled else "❌ O'CHIRILDI"
        await event.reply(f"💬 Lichka avto-javob **{holat}**!")
        return

    if text.startswith("/wait"):
        parts = text.split()
        if len(parts) < 2 or not parts[1].isdigit():
            await event.reply("ℹ️ Format: `/wait 10` (0 = odam sanashni o'chirish)")
            return
        data["wait_comments"] = int(parts[1])
        save_data(data)
        await event.reply(f"✅ Kutish rejimi yangilandi: **{parts[1]} ta odam** komment yozishini kutadi.")
        return

    if text.startswith("/delay"):
        parts = text.split()
        if len(parts) < 2:
            await event.reply("ℹ️ Format: `/delay 10` (sekund)")
            return
        try:
            data["delay_seconds"] = float(parts[1])
            save_data(data)
            await event.reply(f"✅ Kechikish vaqti yangilandi: **{parts[1]} sekund**.")
        except ValueError:
            await event.reply("❌ Faqat raqam yozing. Masalan: `/delay 10`")
        return

    parts = text.split()
    if len(parts) < 3:
        await event.reply(
            "ℹ️ **Format:**\n"
            "`/set ilova promokod id`\n"
            "Masalan:\n"
            "`/set linebet havo 1916056909`\n"
            "`/set linebet qulaylik 1914006651`\n"
            "`/set linebet motor 1918889999`\n\n"
            "Yoki oddiy: `/set linebet 1916056909`\n"
            "*(Rasmni Saved Messages ga tashlab, o'sha rasmga reply qilib yozing!)*"
        )
        return

    app_key = parts[1].lower()
    if app_key not in data["apps"]:
        await event.reply(f"❌ `{app_key}` topilmadi. Mavjudlari: " + ", ".join(data["apps"].keys()))
        return

    # 4 ta qism bo'lsa: /set linebet havo 1916056909
    if len(parts) >= 4:
        promo_key = parts[2].lower()
        new_login = parts[3].strip()
    else:
        # 3 ta qism bo'lsa: /set linebet 1916056909
        promo_key = None
        new_login = parts[2].strip()

    media_msg_id = None
    if event.photo or event.document:
        media_msg_id = event.id
    elif event.is_reply:
        replied = await event.get_reply_message()
        if replied and (replied.photo or replied.document):
            media_msg_id = replied.id

    if promo_key:
        if "promos" not in data["apps"][app_key]:
            data["apps"][app_key]["promos"] = {}
        if promo_key not in data["apps"][app_key]["promos"]:
            data["apps"][app_key]["promos"][promo_key] = {}
        data["apps"][app_key]["promos"][promo_key]["login"] = new_login
        if media_msg_id:
            data["apps"][app_key]["promos"][promo_key]["photo_msg_id"] = media_msg_id
            img_status = "✅ Yangi rasm saqlandi!"
        else:
            img_status = "⚠️ Rasm biriktirilmadi (eski rasm qoldi)."
        save_data(data)
        await event.reply(
            f"✅ **{app_key}** (`{promo_key}`) yangilandi!\n"
            f"- Raqam: `{new_login}`\n"
            f"- {img_status}"
        )
    else:
        data["apps"][app_key]["login"] = new_login
        if media_msg_id:
            data["apps"][app_key]["photo_msg_id"] = media_msg_id
            img_status = "✅ Yangi rasm saqlandi!"
        else:
            img_status = "⚠️ Rasm biriktirilmadi (eski rasm qoldi)."
        save_data(data)
        await event.reply(
            f"✅ **{app_key}** yangilandi!\n"
            f"- Raqam: `{new_login}`\n"
            f"- {img_status}"
        )


# --- FAQAT LICHKA (SHAXSIY XABARLAR) UCHUN AVTO-JAVOB ---
@client.on(events.NewMessage(incoming=True))
async def dm_autoreply(event):
    if not event.is_private:
        return

    sender = await event.get_sender()
    if not sender or getattr(sender, "bot", False):
        return

    me = await client.get_me()
    if sender.id == me.id:
        return

    data = load_data()
    if not data.get("autoreply_enabled", False):
        return

    now = time.time()
    last_time = replied_users.get(sender.id, 0)
    if now - last_time < 86400:
        return

    replied_users[sender.id] = now
    reply_text = data.get("autoreply_text", "Salom! Hozir bandman, tez orada javob beraman.")
    await asyncio.sleep(1.5)
    await event.reply(reply_text)
    logger.info(f"Lichkada avto-javob yuborildi -> user_id: {sender.id}")


# --- ASOSIY KANAL KUZATUVCHI ---
@client.on(events.NewMessage())
async def channel_watcher(event):
    if not event.is_channel:
        return

    data = load_data()
    source_channel = ENV_SOURCE_CHANNEL or data.get("source_channel", "")
    if not source_channel:
        return

    chat = await event.get_chat()
    chat_username = (getattr(chat, "username", "") or "").lower()
    chat_id_str = str(event.chat_id)
    src = str(source_channel).lstrip("@").lower()
    if src not in (chat_username, chat_id_str, chat_id_str.replace("-100", "")):
        return

    msg = event.message
    if msg.id in replied_posts:
        return

    text = (msg.raw_text or "").lower()
    file_name = (msg.file.name.lower() if msg.file and msg.file.name else "")
    combined = f"{text} {file_name}"

    if not any(w in combined for w in data.get("trigger_words", [])):
        return

    matched_key = None
    matched_app = None
    for key, app_info in data["apps"].items():
        if any(kw in combined for kw in app_info["keywords"]):
            matched_key = key
            matched_app = app_info
            break

    if not matched_app:
        return

    # Post matnidan promokodni aniqlash (masalan: havo, qulaylik, motor)
    chosen_promo = None
    promos_dict = matched_app.get("promos", {})
    for pk, pv in promos_dict.items():
        if pk.lower() in combined:
            chosen_promo = pk
            login = pv.get("login", "")
            photo_msg_id = pv.get("photo_msg_id")
            break
    else:
        # Agar maxsus promokod topilmasa, oddiy default qiymatni oladi
        login = matched_app.get("login", "")
        photo_msg_id = matched_app.get("photo_msg_id")

    if not photo_msg_id:
        promo_hint = f" {chosen_promo}" if chosen_promo else ""
        await client.send_message(
            "me",
            f"⚠️ **{matched_key}**{promo_hint} posti chiqdi, lekin rasm biriktirilmagan!"
        )
        return

    # HECH QANDAY "ID:" yoki "Promokod:" yozuvsiz, FAQAT SOF RAQAM!
    caption = str(login).strip()

    try:
        saved_msg = await client.get_messages("me", ids=photo_msg_id)
        if not saved_msg or not saved_msg.media:
            await client.send_message("me", f"❌ **{matched_key}** rasmi Saved Messages dan topilmadi.")
            return

        replied_posts.add(msg.id)

        target_comments = int(data.get("wait_comments", 10))
        delay_seconds = float(data.get("delay_seconds", 10))
        waited = 0

        if target_comments > 0:
            while waited < 60:
                await asyncio.sleep(2)
                waited += 2
                try:
                    replies = await client.get_messages(event.chat_id, reply_to=msg.id, limit=1)
                    if replies.total >= target_comments:
                        logger.info(f"{target_comments} ta komment yetdi! ({waited}s kutildi)")
                        break
                except Exception:
                    break
        else:
            await asyncio.sleep(delay_seconds)

        await client.send_file(
            entity=event.chat_id,
            file=saved_msg.media,
            caption=caption,
            comment_to=msg.id
        )
        tag = f" ({chosen_promo})" if chosen_promo else ""
        await client.send_message("me", f"✅ **{matched_key}**{tag} postiga tashlandi: `{caption}`")
        logger.info(f"Izoh yuborildi: {matched_key}{tag} -> {caption}")
    except Exception as e:
        logger.error(f"Xatolik ({matched_key}): {e}")
        await client.send_message("me", f"❌ Xatolik ({matched_key}): {e}")


# --- UptimeRobot uchun veb-server ---
async def health(request):
    return web.Response(text="OK - Havo AutoBot 24/7 ishlayapti!")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Health server {port}-portda ishga tushdi.")

async def main():
    await start_web()
    await client.start()
    logger.info("Userbot ishga tushdi!")
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())