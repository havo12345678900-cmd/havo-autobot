import os
import base64
import aiohttp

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