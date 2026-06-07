import logging
import sqlite3
import os
from datetime import datetime, time as dtime
import asyncio
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes, MessageHandler, filters
)
from telegram.error import TelegramError

load_dotenv()

# ── Config ───────────────────────────────────────────────
BOT_TOKEN       = os.getenv("BOT_TOKEN")
ADMIN_ID        = int(os.getenv("ADMIN_ID"))
CHANNEL_1       = "@earningloots2612"
CHANNEL_2       = "@earningdiscussloot"
POINTS_REQUIRED = 2
DAILY_POINTS    = 0.5

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ── Database ─────────────────────────────────────────────
def get_conn():
    return sqlite3.connect("bot_data.db")

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id         INTEGER PRIMARY KEY,
            username        TEXT DEFAULT '',
            full_name       TEXT DEFAULT '',
            points          REAL DEFAULT 0,
            referred_by     INTEGER DEFAULT NULL,
            file_given      INTEGER DEFAULT 0,
            is_banned       INTEGER DEFAULT 0,
            is_suspicious   INTEGER DEFAULT 0,
            joined_at       TEXT DEFAULT (datetime('now')),
            last_daily      TEXT DEFAULT NULL,
            channels_joined INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS referrals (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER,
            referred_id INTEGER,
            created_at  TEXT DEFAULT (datetime('now')),
            UNIQUE(referrer_id, referred_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS daily_stats (
            date         TEXT PRIMARY KEY,
            new_users    INTEGER DEFAULT 0,
            panels_given INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    conn.commit()
    conn.close()

# ── Settings (file_id store karne ke liye) ───────────────
def db_get_setting(key):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def db_set_setting(key, value):
    conn = get_conn()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (key, value))
    conn.commit()
    conn.close()

# ── User DB Functions ─────────────────────────────────────
def db_get_user(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def db_add_user(user_id, username, full_name, referred_by=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO users (user_id, username, full_name, referred_by) VALUES (?,?,?,?)",
        (user_id, username or '', full_name or '', referred_by)
    )
    if c.rowcount > 0:
        today = datetime.now().strftime("%Y-%m-%d")
        c.execute("INSERT OR IGNORE INTO daily_stats(date) VALUES(?)", (today,))
        c.execute("UPDATE daily_stats SET new_users=new_users+1 WHERE date=?", (today,))
    conn.commit()
    conn.close()

def db_get_points(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def db_add_point(user_id, amount=1.0):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE users SET points=points+? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

def db_deduct_points(user_id, amount):
    conn = get_conn()
    c = conn.cursor()
    c.execute(
        "UPDATE users SET points = points - ? WHERE user_id=?",
        (amount, user_id)
    )
    conn.commit()
    conn.close()

def db_set_channels_joined(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE users SET channels_joined=1 WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()

def db_mark_file_given(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE users SET file_given=1 WHERE user_id=?", (user_id,))
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("INSERT OR IGNORE INTO daily_stats(date) VALUES(?)", (today,))
    c.execute("UPDATE daily_stats SET panels_given=panels_given+1 WHERE date=?", (today,))
    conn.commit()
    conn.close()

def db_referral_exists(referrer_id, referred_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id FROM referrals WHERE referrer_id=? AND referred_id=?", (referrer_id, referred_id))
    row = c.fetchone()
    conn.close()
    return row is not None

def db_add_referral(referrer_id, referred_id):
    conn = get_conn()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO referrals(referrer_id, referred_id) VALUES(?,?)", (referrer_id, referred_id))
        conn.commit()
        conn.close()
        return True
    except:
        conn.close()
        return False

def db_count_referrals(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (user_id,))
    count = c.fetchone()[0]
    conn.close()
    return count

def db_is_banned(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT is_banned FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] == 1 if row else False

def db_ban_user(user_id, val=1):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE users SET is_banned=? WHERE user_id=?", (val, user_id))
    conn.commit()
    conn.close()

def db_check_daily(user_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT last_daily FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    if not row or not row[0]:
        return True
    last = datetime.strptime(row[0], "%Y-%m-%d").date()
    return last < datetime.now().date()

def db_set_daily(user_id):
    conn = get_conn()
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("UPDATE users SET last_daily=? WHERE user_id=?", (today, user_id))
    conn.commit()
    conn.close()

def db_get_stats():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE channels_joined=1")
    joined = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE file_given=1")
    panels = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE is_banned=1")
    banned = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE is_suspicious=1")
    suspicious = c.fetchone()[0]
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("SELECT new_users, panels_given FROM daily_stats WHERE date=?", (today,))
    row = c.fetchone()
    today_users  = row[0] if row else 0
    today_panels = row[1] if row else 0
    conn.close()
    return total, joined, panels, banned, suspicious, today_users, today_panels

def db_get_recent_users(limit=10):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id, username, full_name, points, file_given, joined_at FROM users ORDER BY joined_at DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

def db_get_leaderboard(limit=10):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT u.user_id, u.username, u.full_name, COUNT(r.referred_id) as refs
        FROM users u
        LEFT JOIN referrals r ON u.user_id=r.referrer_id
        GROUP BY u.user_id
        ORDER BY refs DESC
        LIMIT ?
    """, (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

def db_get_suspicious_users():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT user_id, username, full_name, points FROM users WHERE is_suspicious=1")
    rows = c.fetchall()
    conn.close()
    return rows

def db_get_broadcast_targets(only_no_panel=False):
    conn = get_conn()
    c = conn.cursor()
    if only_no_panel:
        c.execute("SELECT user_id FROM users WHERE file_given=0 AND is_banned=0 AND channels_joined=1")
    else:
        c.execute("SELECT user_id FROM users WHERE is_banned=0")
    rows = [r[0] for r in c.fetchall()]
    conn.close()
    return rows

def db_get_weekly_stats():
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT date, new_users, panels_given FROM daily_stats ORDER BY date DESC LIMIT 7")
    rows = c.fetchall()
    conn.close()
    return rows

# ── Channel Check ─────────────────────────────────────────
async def is_member(bot, user_id, channel):
    try:
        member = await bot.get_chat_member(channel, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramError:
        return False

# ── Helper: Build Main Message ────────────────────────────
def build_main_msg(bot_username, user_id, points, ref_count):
    ref_link = f"https://t.me/{bot_username}?start=ref{user_id}"
    needed   = max(0, POINTS_REQUIRED - points)
    pts_disp = int(points) if points == int(points) else points

    text = (
        f"✅ *Channels Joined!*\n\n"
        f"💰 *Balance:* `{pts_disp}` Point{'s' if pts_disp != 1 else ''}\n\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"👥 *Referral Section*\n"
        f"Apna referral link share karo:\n"
        f"🔗 `{ref_link}`\n\n"
        f"📊 *Total Referrals:* {ref_count}\n\n"
        f"━━━━━━━━━━━━━━━━\n"
    )
    if points < POINTS_REQUIRED:
        text += f"⚠️ *{needed} aur refer karo* aur _Get Your Panel_ pe click karo!\n"
    else:
        text += f"🎉 *Panel unlock ho gaya! Get Your Panel pe click karo!*\n"

    text += f"\n💡 `/daily` se roz extra points lo!"

    kb = [[InlineKeyboardButton("📦 Get Your Panel", callback_data="get_panel")]]
    return text, InlineKeyboardMarkup(kb)

# ── Referral point dena ───────────────────────────────────
async def process_referral(context, user_id):
    user_row = db_get_user(user_id)
    if not user_row:
        return
    ref_id = user_row[4]  # referred_by
    if not ref_id:
        return
    if db_referral_exists(ref_id, user_id):
        return
    ref_user = db_get_user(ref_id)
    if not ref_user or ref_user[6] == 1:  # banned
        return

    db_add_referral(ref_id, user_id)
    db_add_point(ref_id, 1.0)
    ref_pts   = db_get_points(ref_id)
    ref_count = db_count_referrals(ref_id)
    bot_me    = await context.bot.get_me()
    notif_text, notif_kb = build_main_msg(bot_me.username, ref_id, ref_pts, ref_count)
    notif_text = f"🎉 *New Referral!*\n\n" + notif_text
    try:
        await context.bot.send_message(ref_id, notif_text, parse_mode="Markdown", reply_markup=notif_kb)
    except Exception as e:
        logger.warning(f"Could not notify referrer {ref_id}: {e}")

# ── /start ────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    args = context.args

    if db_is_banned(user.id):
        await update.message.reply_text("🚫 Tum ban ho. Admin se contact karo.")
        return

    referred_by = None
    if args and args[0].startswith("ref"):
        try:
            ref_id = int(args[0][3:])
            if ref_id != user.id:
                referred_by = ref_id
        except ValueError:
            pass

    is_new = db_get_user(user.id) is None
    db_add_user(user.id, user.username, user.full_name, referred_by)

    joined_1 = await is_member(context.bot, user.id, CHANNEL_1)
    joined_2 = await is_member(context.bot, user.id, CHANNEL_2)

    if not joined_1 or not joined_2:
        buttons = []
        if not joined_1:
            buttons.append([InlineKeyboardButton("📢 Join Channel 1", url=f"https://t.me/{CHANNEL_1.lstrip('@')}")])
        if not joined_2:
            buttons.append([InlineKeyboardButton("📢 Join Channel 2", url=f"https://t.me/{CHANNEL_2.lstrip('@')}")])
        buttons.append([InlineKeyboardButton("✅ I Joined — Check Now", callback_data="check_join")])
        await update.message.reply_text(
            f"👋 *Welcome, {user.first_name}!*\n\n"
            f"Bot use karne ke liye pehle *dono channels* join karo:\n\n"
            f"1️⃣ {CHANNEL_1}\n"
            f"2️⃣ {CHANNEL_2}\n\n"
            f"Join karne ke baad *'I Joined'* pe click karo ✅",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    db_set_channels_joined(user.id)
    if is_new:
        await process_referral(context, user.id)

    bot_me    = await context.bot.get_me()
    points    = db_get_points(user.id)
    ref_count = db_count_referrals(user.id)
    text, markup = build_main_msg(bot_me.username, user.id, points, ref_count)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=markup)

# ── Callback: Check Join ──────────────────────────────────
async def check_join_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user  = query.from_user

    if db_is_banned(user.id):
        await query.edit_message_text("🚫 Tum ban ho.")
        return

    joined_1 = await is_member(context.bot, user.id, CHANNEL_1)
    joined_2 = await is_member(context.bot, user.id, CHANNEL_2)

    if not joined_1 or not joined_2:
        buttons = []
        if not joined_1:
            buttons.append([InlineKeyboardButton("📢 Join Channel 1", url=f"https://t.me/{CHANNEL_1.lstrip('@')}")])
        if not joined_2:
            buttons.append([InlineKeyboardButton("📢 Join Channel 2", url=f"https://t.me/{CHANNEL_2.lstrip('@')}")])
        buttons.append([InlineKeyboardButton("✅ I Joined — Check Now", callback_data="check_join")])
        await query.edit_message_text(
            f"❌ *Abhi bhi dono channels join nahi kiye!*\n\n"
            f"1️⃣ {CHANNEL_1}\n2️⃣ {CHANNEL_2}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    db_set_channels_joined(user.id)
    await process_referral(context, user.id)

    bot_me    = await context.bot.get_me()
    points    = db_get_points(user.id)
    ref_count = db_count_referrals(user.id)
    text, markup = build_main_msg(bot_me.username, user.id, points, ref_count)
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=markup)

# ── Callback: Get Panel ───────────────────────────────────
async def get_panel_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user  = query.from_user
    user_data = db_get_user(user.id)
    if user_data[5] == 1:
        await query.answer("❌ Tum pehle hi panel le chuke ho!", show_alert=True)
        return

    if db_is_banned(user.id):
        await query.answer("🚫 Tum ban ho.", show_alert=True)
        return

    joined_1 = await is_member(context.bot, user.id, CHANNEL_1)
    joined_2 = await is_member(context.bot, user.id, CHANNEL_2)
    if not joined_1 or not joined_2:
        await query.answer("❌ Pehle dono channels join karo!", show_alert=True)
        return

    points = db_get_points(user.id)
    if points < POINTS_REQUIRED:
        needed = POINTS_REQUIRED - points
        await query.answer(
            f"❌ Points Insufficient!\n"
            f"{needed} aur point{'s' if needed != 1 else ''} chahiye.\n"
            f"2 refer karo aur panel lo! 🎯",
            show_alert=True
        )
        return

    # File ID check karo
    panel_file_id = db_get_setting("panel_file_id")
    if not panel_file_id:
        await query.answer(
            "⏳ Panel abhi setup ho raha hai.\nThodi der mein try karo!",
            show_alert=True
        )
        return

    await query.answer("✅ Panel bheja ja raha hai!", show_alert=False)

    try:
        await context.bot.send_document(
            chat_id=user.id,
            document=panel_file_id,
            caption=(
                "🎉 *Congratulations!*\n\n"
                "✅ Tumhara *Star Panel* yahan hai!\n"
                "File download karo aur enjoy karo 🚀"
            ),
            parse_mode="Markdown"
        )
        db_mark_file_given(user.id)
        db_deduct_points(user.id, POINTS_REQUIRED)
        logger.info(f"Panel claimed by {user.id}")
        logger.info("Sending admin alert...")

        # Admin ko alert
        uname = f"@{user.username}" if user.username else user.full_name
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"📦 *Panel Diya Gaya!*\n\n"
                f"👤 User: {uname}\n"
                f"🆔 ID: `{user.id}`\n"
                f"💰 Points: {points}\n"
                f"📊 Referrals: {db_count_referrals(user.id)}\n"
                f"🕐 Time: {datetime.now().strftime('%d-%m-%Y %H:%M')}"
            ),
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Panel send error: {e}")
        await context.bot.send_message(user.id, "❌ Error aaya. Admin se contact karo.")

# ── /setpanel — Admin file upload kare ───────────────────
async def setpanel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "📁 *Panel File Bhejo!*\n\n"
        "Ab is chat mein HTML file bhejo.\n"
        "Bot automatically save kar lega! ✅",
        parse_mode="Markdown"
    )

async def handle_admin_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != ADMIN_ID:
        return

    # Broadcast mode check
    if ADMIN_ID in broadcast_state:
        await handle_broadcast_msg(update, context)
        return

    # File save karo
    doc = update.message.document
    if not doc:
        return

    file_id = doc.file_id
    db_set_setting("panel_file_id", file_id)
    await update.message.reply_text(
        "✅ *Panel File Save Ho Gayi!*\n\n"
        f"📄 File Name: `{doc.file_name}`\n"
        f"🆔 File ID saved!\n\n"
        "Ab users ko panel milega jab 2 points honge! 🎉",
        parse_mode="Markdown"
    )

# ── /daily ────────────────────────────────────────────────
async def daily_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db_is_banned(user.id):
        await update.message.reply_text("🚫 Tum ban ho.")
        return
    if not db_get_user(user.id):
        await update.message.reply_text("Pehle /start karo!")
        return
    if not db_check_daily(user.id):
        await update.message.reply_text(
            "⏰ *Daily reward pehle le chuke ho!*\n\nKal wapas aao! 🌅",
            parse_mode="Markdown"
        )
        return
    db_add_point(user.id, DAILY_POINTS)
    db_set_daily(user.id)
    pts = db_get_points(user.id)
    pts_disp = int(pts) if pts == int(pts) else pts
    await update.message.reply_text(
        f"🎁 *Daily Reward Mila!*\n\n"
        f"➕ +0.5 Points\n"
        f"💰 *Total Balance:* `{pts_disp}` Points\n\n"
        f"Kal phir aana! 🌟",
        parse_mode="Markdown"
    )

# ── /leaderboard ──────────────────────────────────────────
async def leaderboard_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows   = db_get_leaderboard(10)
    medals = ["🥇","🥈","🥉","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    text   = "🏆 *Top Referrers Leaderboard*\n\n"
    for i, (uid, uname, fname, refs) in enumerate(rows):
        name  = f"@{uname}" if uname else fname or "Unknown"
        text += f"{medals[i]} {name} — *{refs}* referral{'s' if refs != 1 else ''}\n"
    if not rows:
        text += "_Abhi koi referral nahi hua_"
    await update.message.reply_text(text, parse_mode="Markdown")

# ══════════════════════════════════════════════════════════
# ADMIN COMMANDS
# ══════════════════════════════════════════════════════════
def admin_only(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != ADMIN_ID:
            await update.message.reply_text("🚫 Sirf admin use kar sakta hai!")
            return
        await func(update, context)
    return wrapper

@admin_only
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    total, joined, panels, banned, suspicious, today_u, today_p = db_get_stats()
    weekly      = db_get_weekly_stats()
    panel_ready = "✅ Ready" if db_get_setting("panel_file_id") else "❌ Upload karo! (/setpanel)"
    text = (
        f"📊 *Bot Statistics*\n\n"
        f"👥 *Total Users:* `{total}`\n"
        f"✅ *Channels Joined:* `{joined}`\n"
        f"📦 *Panel Mila:* `{panels}`\n"
        f"🚫 *Banned:* `{banned}`\n"
        f"⚠️ *Suspicious:* `{suspicious}`\n"
        f"📁 *Panel File:* {panel_ready}\n\n"
        f"📅 *Aaj Ka Report:*\n"
        f"  • New Users: `{today_u}`\n"
        f"  • Panels Given: `{today_p}`\n\n"
        f"📈 *Last 7 Days:*\n"
    )
    for date, nu, np in reversed(weekly):
        text += f"  `{date}` | 👥 {nu} users | 📦 {np} panels\n"
    await update.message.reply_text(text, parse_mode="Markdown")

@admin_only
async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_recent_users(10)
    text = "👥 Last 10 Users:\n\n"
    for uid, uname, fname, pts, fg, jat in rows:
        name  = f"@{uname}" if uname else fname or "Unknown"
        pts_d = int(pts) if pts == int(pts) else pts
        panel = "✅" if fg else "❌"
        text += f"• {name} | `{uid}` | Pts: {pts_d} | Panel: {panel}\n"
    if not rows:
        text += "_Koi user nahi_"
    await update.message.reply_text(text)

@admin_only
async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: `/ban [user_id]`", parse_mode="Markdown")
        return
    try:
        uid = int(context.args[0])
        db_ban_user(uid, 1)
        await update.message.reply_text(f"🚫 User `{uid}` ban ho gaya!", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID")

@admin_only
async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: `/unban [user_id]`", parse_mode="Markdown")
        return
    try:
        uid = int(context.args[0])
        db_ban_user(uid, 0)
        await update.message.reply_text(f"✅ User `{uid}` unban ho gaya!", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID")

@admin_only
async def checkuser_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: `/checkuser [user_id]`", parse_mode="Markdown")
        return
    try:
        uid = int(context.args[0])
        row = db_get_user(uid)
        if not row:
            await update.message.reply_text("❌ User nahi mila.")
            return
        uid_, uname, fname, pts, ref_by, fg, banned, susp, joined_at, last_daily, ch_joined = row
        refs  = db_count_referrals(uid)
        pts_d = int(pts) if pts == int(pts) else pts
        text  = (
            f"🔍 *User Details*\n\n"
            f"👤 Name: {fname}\n"
            f"🔗 Username: @{uname or 'N/A'}\n"
            f"🆔 ID: `{uid_}`\n"
            f"💰 Points: `{pts_d}`\n"
            f"👥 Referrals: `{refs}`\n"
            f"📦 Panel Mila: {'✅' if fg else '❌'}\n"
            f"✅ Channels Joined: {'Yes' if ch_joined else 'No'}\n"
            f"🚫 Banned: {'Yes' if banned else 'No'}\n"
            f"⚠️ Suspicious: {'Yes' if susp else 'No'}\n"
            f"📅 Joined: `{joined_at}`\n"
            f"🎁 Last Daily: `{last_daily or 'Never'}`\n"
            f"🔁 Referred By: `{ref_by or 'None'}`"
        )
        await update.message.reply_text(text, parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID")

@admin_only
async def suspicious_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db_get_suspicious_users()
    if not rows:
        await update.message.reply_text("✅ Koi suspicious user nahi!")
        return
    text = "⚠️ *Suspicious Users:*\n\n"
    for uid, uname, fname, pts in rows:
        name  = f"@{uname}" if uname else fname or "Unknown"
        pts_d = int(pts) if pts == int(pts) else pts
        text += f"• {name} | `{uid}` | Pts: {pts_d}\n"
    await update.message.reply_text(text, parse_mode="Markdown")

# ── Broadcast ─────────────────────────────────────────────
broadcast_state = {}

@admin_only
async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    broadcast_state[ADMIN_ID] = "all"
    await update.message.reply_text(
        "📢 *Broadcast*\n\nSabko message bhejne ke liye likho:\n_(/cancel se cancel karo)_",
        parse_mode="Markdown"
    )

@admin_only
async def broadcastjoin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    broadcast_state[ADMIN_ID] = "nopanel"
    await update.message.reply_text(
        "📢 *Broadcast (No Panel Users)*\n\nMessage likho:\n_(/cancel se cancel karo)_",
        parse_mode="Markdown"
    )

@admin_only
async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID in broadcast_state:
        del broadcast_state[ADMIN_ID]
    await update.message.reply_text("❌ Cancel ho gaya.")

async def handle_broadcast_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    mode    = broadcast_state.pop(ADMIN_ID)
    msg     = update.message.text
    targets = db_get_broadcast_targets(only_no_panel=(mode == "nopanel"))
    sent    = 0
    failed  = 0
    await update.message.reply_text(f"⏳ {len(targets)} users ko bhej raha hoon...")
    for uid in targets:
        try:
            await context.bot.send_message(uid, msg)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await update.message.reply_text(
        f"✅ *Broadcast Done!*\n\n📤 Sent: `{sent}`\n❌ Failed: `{failed}`",
        parse_mode="Markdown"
    )

async def handle_admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if ADMIN_ID in broadcast_state:
        await handle_broadcast_msg(update, context)

# ── Daily Auto Report ─────────────────────────────────────
async def daily_report_job(context: ContextTypes.DEFAULT_TYPE):
    total, joined, panels, banned, suspicious, today_u, today_p = db_get_stats()
    text = (
        f"📊 *Daily Report — {datetime.now().strftime('%d-%m-%Y')}*\n\n"
        f"👥 Total Users: `{total}`\n"
        f"✅ Channels Joined: `{joined}`\n"
        f"📦 Panels Given Today: `{today_p}`\n"
        f"🆕 New Users Today: `{today_u}`\n"
        f"⚠️ Suspicious: `{suspicious}`\n"
        f"🚫 Banned: `{banned}`"
    )
    try:
        await context.bot.send_message(ADMIN_ID, text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Daily report error: {e}")

# ── Main ──────────────────────────────────────────────────
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("daily", daily_cmd))
    app.add_handler(CommandHandler("leaderboard", leaderboard_cmd))

    # Admin commands
    app.add_handler(CommandHandler("setpanel", setpanel_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CommandHandler("checkuser", checkuser_cmd))
    app.add_handler(CommandHandler("suspicious", suspicious_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("broadcastjoin", broadcastjoin_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))

    # File handler
    app.add_handler(MessageHandler(filters.Document.ALL & filters.User(ADMIN_ID), handle_admin_file))

    # Callback buttons
    app.add_handler(CallbackQueryHandler(check_join_cb, pattern="^check_join$"))
    app.add_handler(CallbackQueryHandler(get_panel_cb, pattern="^get_panel$"))

    # Text handler
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.User(ADMIN_ID), handle_admin_text))

    # Daily report 9 AM
    app.job_queue.run_daily(daily_report_job, time=dtime(hour=9, minute=0))

    logger.info("✅ Bot started!")
    app.run_polling(allowed_updates=Update.ALL_TYPES, poll_interval=0.5, timeout=10)

if __name__ == "__main__":
    main()
