import json, logging, time, sqlite3
from functools import wraps
from uuid import uuid4
import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, InlineQueryResultArticle, InputTextMessageContent
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext, CallbackQueryHandler, InlineQueryHandler
from security import extract_urls, is_whitelisted

with open("config.json") as f:
    CFG = json.load(f)

BOT_TOKEN = CFG["BOT_TOKEN"]
TMDB_API_KEY = CFG["TMDB_API_KEY"]
SHORTENER_API = CFG.get("SHORTENER_API", "")
SHORTENER_DOMAIN = CFG.get("SHORTENER_DOMAIN", "")
WHITELISTED_DOMAINS = CFG.get("WHITELISTED_DOMAINS", [])
ALLOW_ADULT = CFG.get("ALLOW_ADULT", False)
DELETE_AFTER_SECONDS = int(CFG.get("DELETE_AFTER_SECONDS", 60))
ADMINS = set(CFG.get("ADMINS", []))
PAYMENT_PROVIDER = CFG.get("PAYMENT_PROVIDER", "manual")
DOWNLOAD_BOT = CFG.get("DOWNLOAD_BOT", "")
VAST_URL = CFG.get("VAST_URL", "")

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS users(
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    premium INTEGER DEFAULT 0,
    age INTEGER DEFAULT NULL,
    created_at INTEGER
)
""")
conn.commit()

def db_user_ensure(user):
    cur.execute("INSERT OR IGNORE INTO users(user_id, username, created_at) VALUES(?,?,?)",
                (user.id, user.username, int(time.time())))
    conn.commit()

def is_premium(user_id: int) -> bool:
    cur.execute("SELECT premium FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    return bool(row and row[0] == 1)

def set_premium(user_id: int, val: int):
    cur.execute("UPDATE users SET premium=? WHERE user_id=?", (int(val), user_id))
    conn.commit()

def set_age(user_id: int, age: int):
    cur.execute("UPDATE users SET age=? WHERE user_id=?", (age, user_id))
    conn.commit()

def get_age(user_id: int):
    cur.execute("SELECT age FROM users WHERE user_id=?", (user_id,))
    r = cur.fetchone()
    return r[0] if r else None

def admin_only(func):
    @wraps(func)
    def wrapper(update: Update, context: CallbackContext, *args, **kwargs):
        user_id = update.effective_user.id
        if user_id not in ADMINS:
            update.effective_message.reply_text("Admin access required.")
            return
        return func(update, context, *args, **kwargs)
    return wrapper

def shorten(url: str) -> str:
    if not SHORTENER_API:
        return url
    try:
        r = requests.get(f"{SHORTENER_DOMAIN}/api", params={"api": SHORTENER_API, "url": url}, timeout=8)
        j = r.json()
        if j.get("status") == "success" and "shortenedUrl" in j:
            return j["shortenedUrl"]
    except Exception as e:
        logger.warning(f"Shorten failed: {e}")
    return url

def tmdb_get(path, params=None):
    params = params or {}
    params.update({"api_key": TMDB_API_KEY, "language": "en-US"})
    if "include_adult" not in params:
        params["include_adult"] = False
    r = requests.get(f"https://api.themoviedb.org/3/{path}", params=params, timeout=12)
    r.raise_for_status()
    return r.json()

def multi_embed_links(tmdb_id: int, media_type="movie", season=None, episode=None):
    links = []
    if media_type == "movie":
        providers = {
            "AutoEmbed": f"https://player.autoembed.cc/embed/movie/{tmdb_id}",
            "2Embed": f"https://www.2embed.cc/embed/{tmdb_id}",
            "VidSrc Movie": f"https://vidsrc.icu/embed/movie/{tmdb_id}",
            "EmbedSu": f"https://embed.su/list/movie/{tmdb_id}",
        }
    else:
        s = season or 1
        e = episode or 1
        providers = {
            "AutoEmbed": f"https://player.autoembed.cc/embed/tv/{tmdb_id}/{s}/{e}",
            "VidSrc TV": f"https://vidsrc.icu/embed/tv/{tmdb_id}/{s}/{e}",
            "EmbedSu": f"https://embed.su/list/tv/{tmdb_id}",
        }
    providers.update({
        "MultiEmbed 1": f"https://multiembed.mov/?video_id={tmdb_id}",
        "MultiEmbed 2": f"https://multiembed.mov/?video_id={tmdb_id}&source=2",
        "DirectStream 1": f"https://multiembed.mov/directstream.php?video_id={tmdb_id}",
        "DirectStream 2": f"https://multiembed.mov/directstream.php?video_id={tmdb_id}&quality=hd",
    })
    if VAST_URL:
        wrapped = {}
        from requests.utils import quote
        for name, url in providers.items():
            wrapped[name] = f"https://YOURDOMAIN.com/player.html?vast={quote(VAST_URL)}&embed={quote(url)}"
        providers = wrapped
    for name, url in providers.items():
        links.append((name, shorten(url)))
    return links

def schedule_delete(context: CallbackContext, chat_id, message_id):
    context.job_queue.run_once(lambda ctx: ctx.bot.delete_message(chat_id=chat_id, message_id=message_id), int(CFG.get("DELETE_AFTER_SECONDS",60)))

def format_card_en(details):
    title = details.get("title") or details.get("name") or "Unknown"
    year = (details.get("release_date") or details.get("first_air_date") or "----")[:4]
    rating = details.get("vote_average") or 0
    overview = details.get("overview") or "No overview available."
    genres = ", ".join([g["name"] for g in details.get("genres", [])]) if details.get("genres") else ""
    lines = [f"🎬 <b>{title}</b> ({year})", f"⭐ {rating}/10", (f"🎭 {genres}" if genres else ""), f"📝 {overview}"]
    return "\n".join([ln for ln in lines if ln])

def start(update: Update, context: CallbackContext):
    u = update.effective_user
    db_user_ensure(u)
    update.message.reply_text("Welcome! Send a movie or series name to search.\nCommands: /latest /trending /upcoming /series <name> /subscribe /premiumstatus\nNotes: Links auto-delete; only whitelisted links allowed in groups.")

def setage(update: Update, context: CallbackContext):
    u = update.effective_user
    db_user_ensure(u)
    try:
        age = int(context.args[0])
        if age < 0 or age > 120:
            raise ValueError()
        cur.execute("UPDATE users SET age=? WHERE user_id=?", (age, u.id))
        conn.commit()
        update.message.reply_text("Age updated.")
    except Exception:
        update.message.reply_text("Usage: /setage <your_age>")

def premiumstatus(update: Update, context: CallbackContext):
    u = update.effective_user
    db_user_ensure(u)
    cur.execute("SELECT premium FROM users WHERE user_id=?", (u.id,))
    row = cur.fetchone()
    prem = bool(row and row[0]==1)
    update.message.reply_text("Premium: YES ✅" if prem else "Premium: NO ❌")

def grantpremium(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    if user_id not in CFG.get("ADMINS", []):
        update.message.reply_text("Admin access required.")
        return
    try:
        uid = int(context.args[0])
        cur.execute("UPDATE users SET premium=1 WHERE user_id=?", (uid,))
        conn.commit()
        update.message.reply_text(f"Granted premium to {uid}.")
    except Exception:
        update.message.reply_text("Usage: /grantpremium <user_id>")

def subscribe(update: Update, context: CallbackContext):
    update.message.reply_text("Premium unlocks fast access & 'Your File' (download via download bot).\nAdmins: /grantpremium <user_id>")

def latest(update: Update, context: CallbackContext):
    j = tmdb_get("movie/now_playing", {"page": 1, "include_adult": False})
    for item in j.get("results", [])[:6]:
        send_item(update, context, item, media_type="movie")

def trending(update: Update, context: CallbackContext):
    j = tmdb_get("trending/movie/week", {"page": 1, "include_adult": False})
    for item in j.get("results", [])[:6]:
        send_item(update, context, item, media_type="movie")

def upcoming(update: Update, context: CallbackContext):
    j = tmdb_get("movie/upcoming", {"page": 1, "include_adult": False})
    for item in j.get("results", [])[:6]:
        send_item(update, context, item, media_type="movie")

def series(update: Update, context: CallbackContext):
    query = " ".join(context.args) or ""
    if not query:
        update.message.reply_text("Usage: /series <name>")
        return
    j = tmdb_get("search/tv", {"query": query, "include_adult": False})
    if not j.get("results"):
        update.message.reply_text("No results.")
        return
    send_item(update, context, j["results"][0], media_type="tv")

def download_deeplink(tmdb_id: int, media_type: str):
    payload = f"{media_type}:{tmdb_id}"
    username = DOWNLOAD_BOT[1:] if DOWNLOAD_BOT.startswith("@") else DOWNLOAD_BOT
    return f"https://t.me/{username}?start={payload}"

def send_item(update: Update, context: CallbackContext, item, media_type="movie"):
    tmdb_id = item["id"]
    path = f"{'movie' if media_type=='movie' else 'tv'}/{tmdb_id}"

    user_id = update.effective_user.id
    age = get_age(user_id)
    include_adult = bool(ALLOW_ADULT and age is not None and age >= 18)

    details = tmdb_get(path, {"append_to_response": "videos,images", "include_adult": include_adult})
    text = format_card_en(details)

    poster_path = details.get("poster_path")
    poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None

    embed_links = multi_embed_links(tmdb_id, media_type=media_type)
    embed_buttons = [InlineKeyboardButton(f"▶ {name}", url=url) for name, url in embed_links[:3]]
    more_buttons = [InlineKeyboardButton(f"▶ {name}", url=url) for name, url in embed_links[3:6]]

    yt_key = None
    for v in details.get("videos", {}).get("results", []):
        if v.get("site") == "YouTube" and v.get("type") in ("Trailer", "Teaser"):
            yt_key = v.get("key"); break
    trailer_btn = InlineKeyboardButton("🎞 Trailer", url=f"https://youtu.be/{yt_key}") if yt_key else None

    if is_premium(user_id):
        dl_url = download_deeplink(tmdb_id, media_type)
        dl_btn = InlineKeyboardButton("⬇ Your File", url=dl_url)
    else:
        dl_btn = InlineKeyboardButton("🔒 Your File (Premium)", callback_data=f"need_premium:{tmdb_id}:{media_type}")

    rows = []
    if embed_buttons: rows.append(embed_buttons)
    if more_buttons: rows.append(more_buttons)
    bottom = []
    if trailer_btn: bottom.append(trailer_btn)
    bottom.append(dl_btn)
    rows.append(bottom)

    markup = InlineKeyboardMarkup(rows)

    if poster_url:
        msg = update.effective_message.reply_photo(photo=poster_url, caption=text, parse_mode="HTML", reply_markup=markup)
    else:
        msg = update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=markup)

    schedule_delete(context, msg.chat_id, msg.message_id)

def need_premium_cb(update: Update, context: CallbackContext):
    q = update.callback_query
    q.answer("Premium required for 'Your File'. Use /subscribe.")
    q.edit_message_reply_markup(reply_markup=None)

def inline_query(update: Update, context: CallbackContext):
    query = update.inline_query.query.strip()
    if not query:
        return
    j = tmdb_get("search/movie", {"query": query, "include_adult": False})
    results = []
    for m in (j.get("results") or [])[:10]:
        title = m.get("title", "Unknown")
        year = (m.get("release_date") or "----")[:4]
        txt = f"{title} ({year})"
        results.append(InlineQueryResultArticle(id=str(uuid4()), title=txt, input_message_content=InputTextMessageContent(txt)))
    update.inline_query.answer(results, cache_time=60)

def handle_text(update: Update, context: CallbackContext):
    if update.effective_chat.type in ("group", "supergroup"):
        urls = extract_urls(update.effective_message.text or "")
        if urls:
            for u in urls:
                if not is_whitelisted(u, WHITELISTED_DOMAINS):
                    try:
                        update.effective_message.delete(); return
                    except Exception:
                        pass
    query = update.effective_message.text.strip()
    if not query or query.startswith("/"):
        return
    user_id = update.effective_user.id
    age = get_age(user_id)
    include_adult = bool(ALLOW_ADULT and age is not None and age >= 18)
    j = tmdb_get("search/movie", {"query": query, "include_adult": include_adult})
    if not j.get("results"):
        update.effective_message.reply_text("No results found."); return
    send_item(update, context, j["results"][0], media_type="movie")

def error_handler(update: Update, context: CallbackContext):
    logger.exception("Error occurred: %s", context.error)

def main():
    updater = Updater(BOT_TOKEN, use_context=True)
    dp = updater.dispatcher
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("setage", setage, pass_args=True))
    dp.add_handler(CommandHandler("premiumstatus", premiumstatus))
    dp.add_handler(CommandHandler("grantpremium", grantpremium, pass_args=True))
    dp.add_handler(CommandHandler("subscribe", subscribe))
    dp.add_handler(CommandHandler("latest", latest))
    dp.add_handler(CommandHandler("trending", trending))
    dp.add_handler(CommandHandler("upcoming", upcoming))
    dp.add_handler(CommandHandler("series", series, pass_args=True))
    dp.add_handler(CallbackQueryHandler(need_premium_cb, pattern=r"^need_premium:"))
    dp.add_handler(InlineQueryHandler(inline_query))
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, handle_text))
    dp.add_error_handler(error_handler)
    updater.start_polling(); updater.idle()

if __name__ == "__main__":
    main()
