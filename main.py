import aiohttp
import json
import os
import re
import instaloader

from aiohttp import web

TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = 7171269159
CHANNELS = ["@MasakoffVpns"]
SECRET_PATH = "/testinstadownload"
TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"

bot_username = None

async def get_instagram_media(inst_url: str):
    L = instaloader.Instaloader()
    L.context.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    try:
        if '/p/' in inst_url or '/reel/' in inst_url:
            match = re.search(r"/(p|reel)/([^/?]+)", inst_url)
            if not match:
                return None, None
            shortcode = match.group(2)
            post = instaloader.Post.from_shortcode(L.context, shortcode)
            if post.typename == 'GraphSidecar':
                for item in post.get_sidecar_nodes():
                    if item.is_video:
                        return "video", item.video_url
                    else:
                        return "photo", item.display_url
                return None, None
            else:
                if post.is_video:
                    return "video", post.video_url
                else:
                    return "photo", post.url
        elif '/stories/' in inst_url:
            match = re.search(r"/stories/(\w+)/(\d+)", inst_url)
            if not match:
                return None, None
            username, story_id = match.group(1), match.group(2)
            profile = instaloader.Profile.from_username(L.context, username)
            for story in profile.get_stories():
                for item in story.get_items():
                    if str(item.mediaid) == story_id:
                        if item.is_video:
                            return "video", item.video_url
                        else:
                            return "photo", item.url
        return None, None
    except Exception as e:
        print(e)
        return None, None

async def handle(request):
    if request.path != SECRET_PATH:
        return web.Response(text="Bot is running.", status=200)
    if request.method != "POST":
        return web.Response(text="Method Not Allowed", status=405)
    update = await request.json()
    message = update.get("message")
    callback_query = update.get("callback_query")
    if not message and not callback_query:
        return web.Response(text="OK", status=200)
    chat_id = message.get("chat", {}).get("id") if message else callback_query.get("message", {}).get("chat", {}).get("id")
    user_id = message.get("from", {}).get("id") if message else callback_query.get("from", {}).get("id")
    text = message.get("text") if message else None
    data = callback_query.get("data") if callback_query else None
    message_id = callback_query.get("message", {}).get("message_id") if callback_query else None
    if not chat_id or not user_id:
        return web.Response(text="OK", status=200)
    async with aiohttp.ClientSession() as session:
        async def is_subscribed(uid):
            for channel in CHANNELS:
                res = await session.get(f"{TELEGRAM_API}/getChatMember?chat_id={channel}&user_id={uid}")
                d = await res.json()
                if not d.get("ok"):
                    return False
                status = d.get("result", {}).get("status")
                if status not in ["member", "administrator", "creator"]:
                    return False
            return True
        try:
            if text and text.startswith("/start"):
                subscribed = await is_subscribed(user_id)
                if subscribed:
                    await session.post(f"{TELEGRAM_API}/sendMessage", json={
                        "chat_id": chat_id,
                        "text": "📎 Menana Instagram linkini ugrat (post, reels, story).",
                        "parse_mode": "HTML"
                    })
                else:
                    inline_keyboard = [
                        *[[{"text": "📢 Kanala agza bol", "url": f"https://t.me/{ch.replace('@', '')}"}] for ch in CHANNELS],
                        [{"text": "✅ Barlamak", "callback_data": "check_sub"}]
                    ]
                    await session.post(f"{TELEGRAM_API}/sendMessage", json={
                        "chat_id": chat_id,
                        "text": "🔒 Botdan peydalanmak ucin kanala agza bol.",
                        "reply_markup": {"inline_keyboard": inline_keyboard},
                        "parse_mode": "HTML"
                    })
            elif data == "check_sub" and message_id:
                subscribed = await is_subscribed(user_id)
                if subscribed:
                    await session.post(f"{TELEGRAM_API}/editMessageText", json={
                        "chat_id": chat_id,
                        "message_id": message_id,
                        "text": "✅ Agza boldin! Indi link ugrat:",
                        "parse_mode": "HTML"
                    })
                await session.post(f"{TELEGRAM_API}/answerCallbackQuery", json={
                    "callback_query_id": callback_query["id"],
                    "text": "" if subscribed else "❌ Hazir hem agza dal",
                    "show_alert": False
                })
            elif text and "instagram.com" in text:
                subscribed = await is_subscribed(user_id)
                if not subscribed:
                    inline_keyboard = [
                        *[[{"text": "📢 Kanala agza bol", "url": f"https://t.me/{ch.replace('@', '')}"}] for ch in CHANNELS],
                        [{"text": "✅ Barlamak", "callback_data": "check_sub"}]
                    ]
                    await session.post(f"{TELEGRAM_API}/sendMessage", json={
                        "chat_id": chat_id,
                        "text": "🔒 Botdan peydalanmak ucin kanala agza bol.",
                        "reply_markup": {"inline_keyboard": inline_keyboard},
                        "parse_mode": "HTML"
                    })
                    return web.Response(text="OK", status=200)
                url = text.strip()
                wait_res = await session.post(f"{TELEGRAM_API}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": "⏳ Alynmokda, garasyn...",
                    "parse_mode": "HTML"
                })
                wait_json = await wait_res.json()
                wait_id = wait_json["result"]["message_id"]
                try:
                    media_type, media_url = await get_instagram_media(url)
                    if not media_url:
                        raise Exception("Could not extract media URL.")
                    global bot_username
                    if not bot_username:
                        me_res = await session.get(f"{TELEGRAM_API}/getMe")
                        me_json = await me_res.json()
                        bot_username = me_json["result"]["username"]
                    markup = {
                        "inline_keyboard": [
                            [{"text": "🤝 Dostlaryna paylas", "switch_inline_query": "Instagram video download bot 🔥"}]
                        ]
                    }
                    if media_type == "video":
                        await session.post(f"{TELEGRAM_API}/sendVideo", json={
                            "chat_id": chat_id,
                            "video": media_url,
                            "caption": f"📥 Alyndy!\n\nBot: @{bot_username}",
                            "reply_markup": markup,
                            "parse_mode": "HTML"
                        })
                    elif media_type == "photo":
                        await session.post(f"{TELEGRAM_API}/sendPhoto", json={
                            "chat_id": chat_id,
                            "photo": media_url,
                            "caption": f"📥 Alyndy!\n\nBot: @{bot_username}",
                            "reply_markup": markup,
                            "parse_mode": "HTML"
                        })
                    await session.post(f"{TELEGRAM_API}/deleteMessage", json={
                        "chat_id": chat_id,
                        "message_id": wait_id
                    })
                except Exception as e:
                    await session.post(f"{TELEGRAM_API}/sendMessage", json={
                        "chat_id": chat_id,
                        "text": "⚠️ Yalnyslyk cykdy, sonrak barlap gor.",
                        "parse_mode": "HTML"
                    })
                    await session.post(f"{TELEGRAM_API}/sendMessage", json={
                        "chat_id": ADMIN_ID,
                        "text": f"⚠️ Yalnyslyk: {str(e)}\nFoydalanuvchi: {chat_id}",
                        "parse_mode": "HTML"
                    })
                    print(e)
        except Exception as e:
            print(e)
            if ADMIN_ID:
                await session.post(f"{TELEGRAM_API}/sendMessage", json={
                    "chat_id": ADMIN_ID,
                    "text": f"⚠️ Bot durdy!\nSabab: {str(e)}",
                    "parse_mode": "HTML"
                })
    return web.Response(text="OK", status=200)

app = web.Application()
app.add_routes([web.post(SECRET_PATH, handle), web.get('/', handle)])

if __name__ == '__main__':
    web.run_app(app, port=int(os.environ.get("PORT", 8080)))