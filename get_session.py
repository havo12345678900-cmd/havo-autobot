from telethon.sync import TelegramClient
from telethon.sessions import StringSession

print("=== TELEGRAM STRING SESSION OLISH ===")
api_id = int(input("API_ID ni kiriting: ").strip())
api_hash = input("API_HASH ni kiriting: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    session_str = client.session.save()
    print("\n=== SIZNING STRING_SESSION (hech kimga bermang!) ===")
    print(session_str)
    with open("session.txt", "w", encoding="utf-8") as f:
        f.write(session_str)
    print("\n✅ session.txt fayliga ham saqlandi!")
