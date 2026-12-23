
import os, base64, aiohttp
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "")

async def upload_to_github(file_path, content_bytes, commit_msg="Auto update from Telegram"):
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return False
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{file_path}"
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    encoded = base64.b64encode(content_bytes).decode("utf-8")
    async with aiohttp.ClientSession() as session:
        sha = None
        async with session.get(url, headers=headers) as resp:
            if resp.status == 200:
                res_json = await resp.json()
                sha = res_json.get("sha")
        payload = {"message": commit_msg, "content": encoded}
        if sha:
            payload["sha"] = sha
        async with session.put(url, headers=headers, json=payload) as resp:
            return resp.status in (200, 201)

import os
import json
import time
import random
import asyncio
import logging
from datetime import date
from aiohttp import web
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.errors import MsgIdInvalidError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DATA_FILE = "data.json"
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
STRING_SESSION = os.environ.get("STRING_SESSION", "")
ENV_SOURCE_CHANNEL = os.environ.get("SOURCE_CHANNEL", "")

# Dublikat va albomdan himoya
replied_posts = set()
seen_groups = set()
replied_users = {}

# Bot holati va kunlik statistika
bot_paused = False
stats_date = str(date.today())
stats = {"sent": {}, "errors": 0, "skipped": 0}

def check_stats_date():
    global stats_date, stats
    today = str(date.today())
    if today != stats_date:
        stats_date = today
        stats = {"sent": {}, "errors": 0, "skipped": 0}

def load_data():
    with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def save_data(data):
    raw = json.dumps(data, indent=2, ensure_ascii=False)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        f.write(raw)
    try:
        asyncio.get_running_loop().create_task(
            upload_to_github("data.json", raw.encode("utf-8"), "Auto update data.json")
        )
    except RuntimeError:
        pass

client = TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH)


# --- SAVED MESSAGES ORQALI BOSHQARUV ---
@client.on(events.NewMessage(chats="me"))
async def admin_commands(event):
    global bot_paused
    text = (event.raw_text or "").strip()
    cmds = (
        "/set", "/update", "/status", "/wait", "/delay",
        "/autoreply", "/autoreplytext", "/stats", "/pause", "/resume"
    )
    if not any(text.startswith(cmd) for cmd in cmds):
        return

    data = load_data()

    if text.startswith("/pause"):
        bot_paused = True
        await event.reply("⏸ Bot **vaqtincha to'xtatildi** (postlarga tashlamaydi). Yoqish uchun: `/resume`")
        return

    if text.startswith("/resume"):
        bot_paused = False
        await event.reply("▶️ Bot **qayta yoqildi!**")
        return

    if text.startswith("/stats"):
        check_stats_date()
        total_sent = sum(stats["sent"].values())
        lines = [
            f"📈 **Kunlik hisobot ({stats_date}):**",
            f"✅ Jami tashlandi: **{total_sent} ta**",
            f"❌ Xatoliklar: **{stats['errors']} ta**",
            f"⏭ O'tkazib yuborildi (o'chirilgan/albom): **{stats['skipped']} ta**\n"
        ]
        if stats["sent"]:
            lines.append("**Ilovalar bo'yicha:**")
            for k, v in sorted(stats["sent"].items(), key=lambda x: -x[1]):
                lines.append(f"- `{k}`: **{v}** ta")
        else:
            lines.append("Bugun hali bironta postga tashlanmagan.")
        await event.reply("\n".join(lines))
        return

    if text.startswith("/status"):
        wait_c = data.get("wait_comments", 15)
        delay_s = data.get("delay_seconds", 15)
        mode = "⏸ PAUZADA" if bot_paused else "▶️ ISHLAYAPTI"
        ar_on = "✅ YOQILGAN" if data.get("autoreply_enabled", False) else "❌ O'CHIQ"
        ar_text = data.get("autoreply_text", "Salom! Hozir bandman, tez orada javob beraman.")
        lines = [
            f"📊 **Joriy holat:** {mode}",
            f"⏳ Kutish: **{wait_c} ta odam** yoki **~{delay_s}s** (random ±2s)",
            f"💬 Lichka avto-javob: **{ar_on}**",
            f"📝 Matn: `{ar_text}`\n"
        ]
        for k, v in data["apps"].items():
            parts_list = []
            has_local_file = bool(v.get("file") and os.path.exists(v.get("file", "")))
            if v.get("photo_msg_id"):
                parts_list.append(f"default:`{v.get('login', '-')}`✅(TG)")
            elif has_local_file:
                parts_list.append(f"default:`{v.get('login', '-')}`✅(GitHub)")
            promos = v.get("promos", {})
            for pk, pv in promos.items():
                has_img = "✅" if pv.get("photo_msg_id") else "❌"
                parts_list.append(f"{pk}:`{pv.get('login', '-')}`{has_img}")
            if parts_list:
                lines.append(f"- **{k}**: " + " | ".join(parts_list))
            else:
                lines.append(f"- **{k}**: `{v.get('login', '-')}` (❌ rasm yo'q)")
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
        if len(parts) == 2 and parts[1].isdigit():
            data["wait_comments"] = int(parts[1])
            save_data(data)
            delay_s = data.get("delay_seconds", 15)
            await event.reply(f"✅ Kutish yangilandi: **{parts[1]} ta odam** yoki **~{delay_s}s**.")
            return
        elif len(parts) >= 3 and parts[1].isdigit():
            try:
                new_comments = int(parts[1])
                new_delay = float(parts[2])
                data["wait_comments"] = new_comments
                data["delay_seconds"] = new_delay
                save_data(data)
                await event.reply(
                    f"✅ Yangilandi!\n"
                    f"- Odam soni: **{new_comments} ta**\n"
                    f"- Kutish: **~{new_delay} sekund** (random ±2s)"
                )
                return
            except ValueError:
                pass
        await event.reply("ℹ️ Format: `/wait 15 15` (odam soni va sekund)")
        return

    if text.startswith("/delay"):
        parts = text.split()
        if len(parts) < 2:
            await event.reply("ℹ️ Format: `/delay 15`")
            return
        try:
            data["delay_seconds"] = float(parts[1])
            save_data(data)
            wait_c = data.get("wait_comments", 15)
            await event.reply(f"✅ Vaqt yangilandi: **{wait_c} ta odam** yoki **~{parts[1]}s**.")
        except ValueError:
            await event.reply("❌ Faqat raqam yozing. Masalan: `/delay 15`")
        return

    parts = text.split()
    if len(parts) < 3:
        await event.reply(
            "ℹ️ **Format:**\n"
            "`/set ilova id` (hamma promokod uchun umumiy)\n"
            "Masalan: `/set 1xbet 1920676217`\n\n"
            "Yoki alohida promokod uchun:\n"
            "`/set linebet havo 1916056909`"
        )
        return

    app_key = parts[1].lower()
    if app_key not in data["apps"]:
        await event.reply(f"❌ `{app_key}` topilmadi. Mavjudlari: " + ", ".join(data["apps"].keys()))
        return

    if len(parts) >= 4:
        promo_key = parts[2].lower()
        new_login = parts[3].strip()
    else:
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
        data["apps"][app_key].setdefault("promos", {})
        data["apps"][app_key]["promos"].setdefault(promo_key, {})
        data["apps"][app_key]["promos"][promo_key]["login"] = new_login
        if media_msg_id:
            data["apps"][app_key]["promos"][promo_key]["photo_msg_id"] = media_msg_id
            img_status = "✅ Yangi rasm saqlandi!"
        else:
            img_status = "⚠️ Rasm biriktirilmadi (eski rasm qoldi)."
        save_data(data)
        await event.reply(f"✅ **{app_key}** (`{promo_key}`) yangilandi!\n- Raqam: `{new_login}`\n- {img_status}")
    else:
        data["apps"][app_key]["login"] = new_login
        if media_msg_id:
            data["apps"][app_key]["photo_msg_id"] = media_msg_id
            img_status = "✅ Yangi rasm saqlandi!"
        else:
            img_status = "⚠️ Rasm biriktirilmadi (eski rasm qoldi)."
        save_data(data)
        await event.reply(f"✅ **{app_key}** (default) yangilandi!\n- Raqam: `{new_login}`\n- {img_status}")


# --- FAQAT LICHKA UCHUN AVTO-JAVOB ---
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
    if now - replied_users.get(sender.id, 0) < 86400:
        return
    replied_users[sender.id] = now
    reply_text = data.get("autoreply_text", "Salom! Hozir bandman, tez orada javob beraman.")
    await asyncio.sleep(1.5)
    await event.reply(reply_text)


# --- ASOSIY POSTNI QAYTA ISHLASH FUNKSIYASI ---
async def process_channel_post(event):
    global bot_paused
    if bot_paused or not event.is_channel:
        return

    data = load_data()
    source_channel = ENV_SOURCE_CHANNEL or data.get("source_channel", "")
    if not source_channel:
        return

    chat = await event.get_chat()
    chat_username = (getattr(chat, "username", "") or "").lower()
    chat_id_str = str(event.chat_id)
    sources = [s.strip().lstrip("@").lower() for s in str(source_channel).split(",") if s.strip()]
    chat_variants = {chat_username, chat_id_str, chat_id_str.replace("-100", "")}
    if not any(s in chat_variants for s in sources):
        return

    msg = event.message
    if msg.id in replied_posts:
        return

    # Albom (bir nechta rasm) dublikatidan himoya
    if msg.grouped_id:
        if msg.grouped_id in seen_groups:
            return
        seen_groups.add(msg.grouped_id)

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

    chosen_promo = None
    promos_dict = matched_app.get("promos", {})
    for pk, pv in promos_dict.items():
        if pk.lower() in combined:
            chosen_promo = pk
            login = pv.get("login", "")
            photo_msg_id = pv.get("photo_msg_id")
            local_file = None
            break
    else:
        login = matched_app.get("login", "")
        photo_msg_id = matched_app.get("photo_msg_id")
        local_file = matched_app.get("file")

    # Avval Telegram (Saved Messages) rasmini tekshiradi, bo'lmasa GitHub faylidan oladi!
    file_to_send = None
    if photo_msg_id:
        saved_msg = await client.get_messages("me", ids=photo_msg_id)
        if saved_msg and saved_msg.media:
            file_to_send = saved_msg.media

    if not file_to_send and local_file and os.path.exists(local_file):
        file_to_send = local_file

    if not file_to_send:
        promo_hint = f" {chosen_promo}" if chosen_promo else ""
        await client.send_message(
            "me",
            f"⚠️ **{matched_key}**{promo_hint} posti chiqdi, lekin rasm topilmadi (Saved Messages da ham, `{local_file}` da ham)!"
        )
        return

    caption = str(login).strip()
    replied_posts.add(msg.id)
    check_stats_date()

    try:
        target_comments = int(data.get("wait_comments", 15))
        base_delay = float(data.get("delay_seconds", 15))
        # Tasodifiy (random ±2s) kutish vaqti
        max_wait_seconds = max(3.0, base_delay + random.uniform(-2.0, 2.0))
        waited = 0.0

        if target_comments > 0 and max_wait_seconds > 0:
            while waited < max_wait_seconds:
                step = min(1.5, max_wait_seconds - waited)
                await asyncio.sleep(step)
                waited += step
                try:
                    replies = await client.get_messages(event.chat_id, reply_to=msg.id, limit=1)
                    if replies.total >= target_comments:
                        logger.info(f"{target_comments} ta komment yetdi! ({waited:.1f}s kutildi)")
                        break
                except Exception:
                    break
        elif max_wait_seconds > 0:
            await asyncio.sleep(get_smart_delay(max_wait_seconds))

                _chk_app = app_key if 'app_key' in locals() else ''
        if _chk_app and not is_app_allowed(_chk_app):
            return
        await client.send_file(
            entity=event.chat_id,
            file=file_to_send,
            caption=caption,
            comment_to=msg.id
        )
        if 'record_pro_stat' in globals():
            try:
                _ch_title = getattr(event.chat, 'title', None) or str(event.chat_id)
                _app_name = app_key if 'app_key' in locals() else 'auto'
                record_pro_stat(str(_app_name), str(_ch_title))
            except Exception:
                pass
        tag = f" ({chosen_promo})" if chosen_promo else ""
        stats["sent"][matched_key] = stats["sent"].get(matched_key, 0) + 1
        await client.send_message("me", f"✅ **{matched_key}**{tag} postiga tashlandi: `{caption}` ({waited:.1f}s)")
        logger.info(f"Izoh yuborildi: {matched_key}{tag} -> {caption}")

    except MsgIdInvalidError:
        stats["skipped"] += 1
        logger.warning(f"Post o'chirilgan yoki komment yopiq ({matched_key}), jimgina o'tkazib yuborildi.")
    except Exception as e:
        err_text = str(e)
        if "GetDiscussionMessageRequest" in err_text or "message ID used in the peer was invalid" in err_text:
            stats["skipped"] += 1
            logger.warning(f"Albom/o'chirilgan post ({matched_key}): {err_text}")
        else:
            stats["errors"] += 1
            logger.error(f"Xatolik ({matched_key}): {e}")
            await client.send_message("me", f"❌ Xatolik ({matched_key}): {e}")


# Yangi postlar va TAHRIRLANGAN postlarni tutish
@client.on(events.NewMessage())
async def channel_watcher(event):
    if _bot_paused:
        return
    await process_channel_post(event)

# MessageEdited o'chirildi - bitta postga 2 marta javob bermasligi uchun
# @client.on(events.MessageEdited())
# async def channel_editor_watcher(event):
#     await process_channel_post(event)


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

# === HAVO AUTOBOT PRO MODULE (Log, Backup, Test, Anti-Spam) ===
import collections
from telethon.errors import FloodWaitError

_processed_posts = collections.deque(maxlen=200)

async def send_pro_log(text):
    """Saved Messages ga real-vaqtda hisobot yuborish"""
    try:
        await client.send_message("me", text)
    except Exception as e:
        print(f"[PRO LOG] xato: {e}")

@client.on(events.NewMessage(outgoing=True, pattern=r'^/backup$'))
async def _cmd_backup(event):
    """Barcha joriy data.json sozlamalarini majburiy GitHub ga saqlash"""
    try:
        data = load_data()
        raw = json.dumps(data, indent=2, ensure_ascii=False)
        ok = await upload_to_github("data.json", raw.encode("utf-8"), "Manual /backup from Telegram")
        if ok:
            await event.reply("✅ **Backup muvaffaqiyatli!**\n`data.json` GitHub ga saqlandi.")
        else:
            await event.reply("⚠️ GitHub ga yuklanmadi. Render da `GITHUB_TOKEN` va `GITHUB_REPO` ni tekshiring.")
    except Exception as e:
        await event.reply(f"❌ Backup xatolik: `{e}`")

@client.on(events.NewMessage(outgoing=True, pattern=r'^/test(?:\s+(\S+))?$'))
async def _cmd_test(event):
    """Ilova rasmi va ID sini Saved Messages da sinab ko'rish: /test 1xbet"""
    app_key = (event.pattern_match.group(1) or "").strip().lower()
    data = load_data()
    apps = data.get("apps", {})
    if not app_key:
        keys = ", ".join(f"`{k}`" for k in apps.keys())
        await event.reply(f"ℹ️ Foydalanish: `/test <ilova>`\nMavjudlari: {keys}")
        return
    if app_key not in apps:
        await event.reply(f"❌ `{app_key}` topilmadi.")
        return
    info = apps[app_key]
    login = info.get("login", "-")
    file_path = info.get("file", "")
    caption = f"🧪 **TEST REJIM**\nIlova: `{app_key}`\nID: `{login}`"
    try:
        if file_path and os.path.exists(file_path):
            await client.send_file("me", file_path, caption=caption)
        else:
            await client.send_message("me", caption + "\n⚠️ Rasm fayli topilmadi (❌ rasm yo'q).")
    except FloodWaitError as fw:
        await asyncio.sleep(fw.seconds)
        await event.reply(f"⏳ FloodWait: {fw.seconds}s kutilmoqda.")
    except Exception as e:
        await event.reply(f"❌ Test xatolik: `{e}`")

@client.on(events.NewMessage(outgoing=True, pattern=r'^/pro$'))
async def _cmd_pro_status(event):
    """PRO modul holati"""
    data = load_data()
    gh_status = "✅ Ulangan" if (GITHUB_TOKEN and GITHUB_REPO) else "❌ Ulanmagan"
    await event.reply(
        "🚀 **HAVO AUTOBOT PRO HOLATI**\n"
        f"• GitHub sinxron: {gh_status}\n"
        f"• Repo: `{GITHUB_REPO or '-'}`\n"
        f"• Keep-Alive: ✅ Har 3 daqiqada (180s)\n"
        f"• Anti-dublikat xotira: {len(_processed_posts)}/200 ta post\n"
        "• Buyruqlar: `/backup`, `/test <ilova>`, `/pro`"
    )
# === /HAVO AUTOBOT PRO MODULE ===

# === HAVO AUTOBOT PRO v2 (Stats, Pause/Resume, Random Delay, Retry) ===
import random
from datetime import datetime

_bot_paused = False
_stats_data = {
    "date": datetime.now().strftime("%Y-%m-%d"),
    "today_total": 0,
    "all_time_total": 0,
    "by_app": {},
    "by_channel": {}
}

def _reset_stats_if_new_day():
    today = datetime.now().strftime("%Y-%m-%d")
    if _stats_data["date"] != today:
        _stats_data["date"] = today
        _stats_data["today_total"] = 0

def record_pro_stat(app_key, channel_name="unknown"):
    _reset_stats_if_new_day()
    _stats_data["today_total"] += 1
    _stats_data["all_time_total"] += 1
    _stats_data["by_app"][app_key] = _stats_data["by_app"].get(app_key, 0) + 1
    _stats_data["by_channel"][channel_name] = _stats_data["by_channel"].get(channel_name, 0) + 1

def get_smart_delay(base_seconds):
    """Tabiiy odam harakatidek ±3..7 soniya tasodifiy farq qo'shish"""
    offset = random.randint(-3, 7)
    return max(5, int(base_seconds) + offset)

async def send_with_retry(coro_factory, retries=3, delay=5):
    """Internet yoki Telegram uzilishida 2-3 marta qayta urinish (Retry)"""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            return await coro_factory()
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds)
            last_err = fw
        except Exception as e:
            last_err = e
            if attempt < retries:
                await asyncio.sleep(delay)
    raise last_err

@client.on(events.NewMessage(outgoing=True, pattern=r'^/pause$'))
async def _cmd_pause(event):
    global _bot_paused, bot_paused
    _bot_paused = True
    bot_paused = True
    await event.reply("⏸ **Bot vaqtincha to'xtatildi (PAUZA).**\nQayta yoqish uchun `/resume` yuboring.")

@client.on(events.NewMessage(outgoing=True, pattern=r'^/resume$'))
async def _cmd_resume(event):
    global _bot_paused, bot_paused
    _bot_paused = False
    bot_paused = False
    await event.reply("▶️ **Bot qayta ishga tushirildi!**\nYangi postlar kuzatilmoqda.")

@client.on(events.NewMessage(outgoing=True, pattern=r'^/stats$'))
async def _cmd_stats(event):
    _reset_stats_if_new_day()
    apps_txt = "\n".join(f"  • `{k}`: {v} ta" for k, v in _stats_data["by_app"].items()) or "  • Hozircha yo'q"
    ch_txt = "\n".join(f"  • `{k}`: {v} ta" for k, v in _stats_data["by_channel"].items()) or "  • Hozircha yo'q"
    status = "⏸ PAUZADA" if _bot_paused else "✅ FAOL"
    await event.reply(
        f"📊 **HAVO AUTOBOT STATISTIKASI ({_stats_data['date']})**\n"
        f"• Holat: {status}\n"
        f"• Bugungi javoblar: **{_stats_data['today_total']}** ta\n"
        f"• Jami (ishga tushgandan beri): **{_stats_data['all_time_total']}** ta\n\n"
        f"📱 **Ilovalar bo'yicha:**\n{apps_txt}\n\n"
        f"📢 **Kanallar bo'yicha:**\n{ch_txt}"
    )
# === /HAVO AUTOBOT PRO v2 ===

# === HAVO AUTOBOT PRO v3 (Promo/Ilova Filtrlash: /mode, /only) ===
_reply_mode = "auto"      # "auto" | "only" | "off"
_allowed_apps = set()     # Faqat ruxsat berilgan ilovalar (masalan: {"1xbet", "dbbet"})

def is_app_allowed(app_key):
    """Agar /only yoqilgan bo'lsa, faqat ro'yxatdagi ilovalarni o'tkazadi"""
    if _reply_mode == "off":
        return False
    if _reply_mode == "only":
        return str(app_key).strip().lower() in _allowed_apps
    return True

@client.on(events.NewMessage(outgoing=True, pattern=r'^/mode(?:\s+(.+))?$'))
async def _cmd_mode(event):
    global _reply_mode, _allowed_apps
    arg = (event.pattern_match.group(1) or "").strip().lower()
    if not arg:
        apps_list = ", ".join(f"`{a}`" for a in sorted(_allowed_apps)) or "barchasi"
        await event.reply(
            f"🎛 **JORIY REJIM:** `{_reply_mode}`\n"
            f"• Ruxsat etilgan ilovalar: {apps_list}\n\n"
            "**O'zgartirish uchun:**\n"
            "• `/mode auto` — farqi yo'q, hammasini avto tashlaydi\n"
            "• `/mode only 1xbet dbbet` — faqat ko'rsatilgan 1–4 ta ilovani tashlaydi\n"
            "• `/mode off` — vaqtincha to'xtatish"
        )
        return

    if arg == "auto":
        _reply_mode = "auto"
        _allowed_apps.clear()
        await event.reply("✅ **Rejim: AUTO.** Endi barcha mos ilovalarni tashlaydi.")
    elif arg == "off":
        _reply_mode = "off"
        await event.reply("⛔ **Rejim: OFF.** Promokodlar tashlanmaydi.")
    elif arg.startswith("only "):
        names = [x.strip() for x in arg[5:].replace(",", " ").split() if x.strip()]
        if not names:
            await event.reply("ℹ️ Misol: `/mode only 1xbet dbbet`")
            return
        _reply_mode = "only"
        _allowed_apps = set(names)
        await event.reply(
            f"🎯 **Rejim: ONLY.** Endi faqat mana shular tashlanadi:\n"
            + ", ".join(f"`{x}`" for x in sorted(_allowed_apps))
        )
    else:
        await event.reply("ℹ️ Noma'lum rejim. `/mode` yozib namunalarni ko'ring.")
# === /HAVO AUTOBOT PRO v3 ===



# === HAVO AUTOBOT PRO v5 (Avto Promokod -> ID/Rasm bog'lamasi: /setpromo) ===
@client.on(events.NewMessage(outgoing=True, pattern=r'^/setpromo\s+(\S+)\s+(\S+)\s+(\S+)
    asyncio.run(main())


# === AUTO KEEP-ALIVE (Har 3 daqiqada o'zini uyg'otish) ===
async def _keep_alive_pinger():
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    while True:
        try:
            await asyncio.sleep(180)
            req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
            await asyncio.to_thread(urllib.request.urlopen, req, timeout=15)
        except Exception as e:
            print(f"[KeepAlive] xatolik: {e}")

def _start_keep_alive_thread():
    import threading
    import time
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    def _runner():
        while True:
            time.sleep(180)
            try:
                req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
                with urllib.request.urlopen(req, timeout=15):
                    pass
            except Exception as e:
                print(f"[KeepAlive] xatolik: {e}")
    t = threading.Thread(target=_runner, daemon=True)
    t.start()

_start_keep_alive_thread()
# === /AUTO KEEP-ALIVE ===







))
async def _cmd_setpromo(event):
    """Misol: /setpromo dbbet pul 1920676217 (xabarga rasm biriktirib yuboriladi)"""
    app_key = event.pattern_match.group(1).strip().lower()
    promo_key = event.pattern_match.group(2).strip().lower()
    login_id = event.pattern_match.group(3).strip()

    combo_key = f"{app_key}_{promo_key}"
    os.makedirs("images", exist_ok=True)
    file_path = ""
    if event.photo or event.document:
        file_path = f"images/{combo_key}.jpg"
        await event.download_media(file=file_path)

    data = load_data()
    promos = data.setdefault("promos", {})
    promos[combo_key] = {
        "app": app_key,
        "promo": promo_key,
        "login": login_id,
        "file": file_path
    }
    save_data(data)

    rasm_info = "✅ Rasm saqlandi" if file_path else "⚠️ Rasm biriktirilmadi"
    await event.reply(
        f"✅ **Promokod bog'lamasi saqlandi!**\n"
        f"• Ilova: `{app_key}`\n"
        f"• Promokod: `{promo_key.upper()}`\n"
        f"• ID: `{login_id}`\n"
        f"• Rasm: {rasm_info}\n\n"
        f"Endi postda `{promo_key.upper()}` chiqsa, faqat shu ID va rasm tashlanadi."
    )

@client.on(events.NewMessage(outgoing=True, pattern=r'^/promos
    asyncio.run(main())


# === AUTO KEEP-ALIVE (Har 3 daqiqada o'zini uyg'otish) ===
async def _keep_alive_pinger():
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    while True:
        try:
            await asyncio.sleep(180)
            req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
            await asyncio.to_thread(urllib.request.urlopen, req, timeout=15)
        except Exception as e:
            print(f"[KeepAlive] xatolik: {e}")

def _start_keep_alive_thread():
    import threading
    import time
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    def _runner():
        while True:
            time.sleep(180)
            try:
                req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
                with urllib.request.urlopen(req, timeout=15):
                    pass
            except Exception as e:
                print(f"[KeepAlive] xatolik: {e}")
    t = threading.Thread(target=_runner, daemon=True)
    t.start()

_start_keep_alive_thread()
# === /AUTO KEEP-ALIVE ===







))
async def _cmd_list_promos(event):
    """Saqlangan barcha promokod -> ID ro'yxatini ko'rish"""
    data = load_data()
    promos = data.get("promos", {})
    if not promos:
        await event.reply("ℹ️ Hozircha `/setpromo` bilan hech narsa saqlanmagan.\nMisol: `/setpromo dbbet pul 1920676217` (rasm bilan)")
        return
    lines = [f"• `{v['app']}` + **`{v['promo'].upper()}`** → `{v['login']}`" for v in promos.values()]
    await event.reply("🎁 **SAQLANGAN PROMOKODLAR:**\n" + "\n".join(lines))

def get_promo_override(app_key, post_text):
    """Postdagi promokodga mos alohida ID/rasm bo'lsa, o'shani qaytaradi"""
    promo = extract_promo_from_text(post_text) if 'extract_promo_from_text' in globals() else None
    if not promo:
        return None
    data = load_data()
    return data.get("promos", {}).get(f"{str(app_key).lower()}_{promo}")
# === /HAVO AUTOBOT PRO v5 ===

if __name__ == "__main__":
    asyncio.run(main())


# === AUTO KEEP-ALIVE (Har 3 daqiqada o'zini uyg'otish) ===
async def _keep_alive_pinger():
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    while True:
        try:
            await asyncio.sleep(180)
            req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
            await asyncio.to_thread(urllib.request.urlopen, req, timeout=15)
        except Exception as e:
            print(f"[KeepAlive] xatolik: {e}")

def _start_keep_alive_thread():
    import threading
    import time
    import urllib.request
    ping_url = os.environ.get("RENDER_EXTERNAL_URL") or "https://havo-autobot.onrender.com"
    def _runner():
        while True:
            time.sleep(180)
            try:
                req = urllib.request.Request(ping_url, headers={"User-Agent": "KeepAlive/1.0"}, method="HEAD")
                with urllib.request.urlopen(req, timeout=15):
                    pass
            except Exception as e:
                print(f"[KeepAlive] xatolik: {e}")
    t = threading.Thread(target=_runner, daemon=True)
    t.start()

_start_keep_alive_thread()
# === /AUTO KEEP-ALIVE ===








