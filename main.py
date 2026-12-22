import os
import json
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

def load_data():
    with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

client = TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH)

# --- SAVED MESSAGES ORQALI BOSHQARUV ---
# /set linebet 1914006651 HAVO  (rasmga reply qilib yozing)
# /wait 10   -> 10 ta odam komment yozishini kutadi (0 = o'chirish)
# /delay 10  -> agar /wait 0 bo'lsa, 10 sekund kutib tashlaydi
# /status    -> joriy holatni ko'rish
@client.on(events.NewMessage(chats="me"))
async def admin_commands(event):
    text = (event.raw_text or "").strip()
    if not any(text.startswith(cmd) for cmd in ("/set", "/update", "/status", "/wait", "/delay")):
        return

    data = load_data()

    if text.startswith("/status"):
        wait_c = data.get("wait_comments", 10)
        delay_s = data.get("delay_seconds", 10)
        lines = [
            "📊 **Joriy ilovalar holati:**",
            f"⏳ Kutish: **{wait_c} ta odam** | Sekund: **{delay_s}s**\n"
        ]
        for k, v in data["apps"].items():
            promo = v.get("promo", "-")
            has_img = "✅ rasm bor" if v.get("photo_msg_id") else "❌ rasm yo'q"
            lines.append(f"- **{k}**: ID `{v.get('login', '-')}` | Promo `{promo}` ({has_img})")
        await event.reply("\n".join(lines))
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
            "`/set ilova_nomi id promokod`\n"
            "Masalan:\n"
            "`/set linebet 1914006651 HAVO`\n\n"
            "*(Yangi rasmni Saved Messages ga tashlab, o'sha rasmga reply qilib yozing!)*"
        )
        return

    app_key = parts[1].lower()
    new_login = parts[2].strip()
    new_promo = parts[3].strip() if len(parts) >= 4 else None

    if app_key not in data["apps"]:
        await event.reply(f"❌ `{app_key}` topilmadi. Mavjudlari: " + ", ".join(data["apps"].keys()))
        return

    data["apps"][app_key]["login"] = new_login
    if new_promo is not None:
        data["apps"][app_key]["promo"] = new_promo

    media_msg_id = None
    if event.photo or event.document:
        media_msg_id = event.id
    elif event.is_reply:
        replied = await event.get_reply_message()
        if replied and (replied.photo or replied.document):
            media_msg_id = replied.id

    if media_msg_id:
        data["apps"][app_key]["photo_msg_id"] = media_msg_id
        img_status = "✅ Yangi rasm (Saved Messages ID) saqlandi!"
    else:
        img_status = "⚠️ Rasm biriktirilmadi (eski rasm o'zgarishsiz qoldi)."

    save_data(data)
    promo_text = data["apps"][app_key].get("promo", "-")
    await event.reply(
        f"✅ **{app_key}** yangilandi!\n"
        f"- ID: `{new_login}`\n"
        f"- Promokod: `{promo_text}`\n"
        f"- {img_status}"
    )


# --- ASOSIY KUZATUVCHI ---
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

    photo_msg_id = matched_app.get("photo_msg_id")
    if not photo_msg_id:
        await client.send_message("me", f"⚠️ **{matched_key}** posti chiqdi, lekin rasm biriktirilmagan! (`/set {matched_key} ID PROMO` yuboring)")
        return

    login = matched_app.get("login", "")
    promo = matched_app.get("promo", "")
    caption = f"ID: {login}\nPromokod: {promo}" if promo else f"ID: {login}"

    try:
        saved_msg = await client.get_messages("me", ids=photo_msg_id)
        if not saved_msg or not saved_msg.media:
            await client.send_message("me", f"❌ **{matched_key}** rasmi Saved Messages dan topilmadi (o'chirib yuborilgan bo'lishi mumkin).")
            return

        replied_posts.add(msg.id)

        # --- KUTISH QISMI: 10 ta odam yozishini kutish yoki sekund ---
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
        await client.send_message("me", f"✅ **{matched_key}** postiga izoh tashlandi!\n{caption}")
        logger.info(f"Izoh yuborildi: {matched_key} (Post ID: {msg.id})")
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