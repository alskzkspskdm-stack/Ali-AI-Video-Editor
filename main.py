
import os
import sqlite3
import logging
import asyncio
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from magic_hour import Client

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ==========================================
# Ali AI Video Editor
# ==========================================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
MAGIC_HOUR_API_KEY = os.getenv("MAGIC_HOUR_API_KEY")

OWNER_ID = 9028652069
DB_NAME = "ali_video.db"

MODEL = "ltx-2.5"
RESOLUTION = "480p"
VIDEO_DURATION = 5
VIDEO_AUDIO = False

# التجربة الأولى للمالك فقط
OWNER_TEST_ENABLED = True

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("AliAI")


# ==========================================
# الخدمات
# ==========================================

SERVICES = {
    "video": {
        "name": "🎬 صناعة فيديو بالذكاء الاصطناعي",
        "points": 50,
        "stars": 50,
    },
    "cinema": {
        "name": "🎥 أكشن ومشاهد سينمائية",
        "points": 80,
        "stars": 100,
    },
    "gaming": {
        "name": "🎮 مونتاج الألعاب",
        "points": 70,
        "stars": 120,
    },
    "anime": {
        "name": "🎨 تصميم لوغو أنمي",
        "points": 60,
        "stars": 150,
    },
    "image": {
        "name": "🖼️ تعديل الصور",
        "points": 100,
        "stars": 200,
    },
    "editing": {
        "name": "✂️ مونتاج الفيديوهات",
        "points": 120,
        "stars": 200,
    },
    "intro": {
        "name": "✨ تصميم مقدمة فيديو",
        "points": 140,
        "stars": 200,
    },
    "thumbnail": {
        "name": "🖌️ تصميم صورة مصغرة",
        "points": 150,
        "stars": 200,
    },
    "creative": {
        "name": "🌌 تصميم إبداعي متنوع",
        "points": 200,
        "stars": 200,
    },
}

VIDEO_SERVICES = {
    "video",
    "cinema",
    "gaming",
    "intro",
    "creative",
}


# ==========================================
# قاعدة البيانات
# ==========================================

def db():
    return sqlite3.connect(DB_NAME)


def init_db():
    con = db()
    cur = con.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            points INTEGER DEFAULT 50,
            last_daily TEXT,
            referred_by INTEGER
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            service TEXT,
            description TEXT,
            payment_type TEXT,
            amount INTEGER,
            status TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            charge_id TEXT PRIMARY KEY,
            user_id INTEGER,
            order_id INTEGER,
            stars INTEGER,
            created_at TEXT
        )
    """)

    con.commit()
    con.close()


def get_user(user_id):
    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT points FROM users WHERE user_id = ?",
        (user_id,)
    )

    result = cur.fetchone()
    con.close()

    return result[0] if result else 0


def register_user(user_id, referrer=None):
    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT user_id FROM users WHERE user_id = ?",
        (user_id,)
    )

    if cur.fetchone():
        con.close()
        return False

    valid_referrer = None

    if referrer and referrer != user_id:
        cur.execute(
            "SELECT user_id FROM users WHERE user_id = ?",
            (referrer,)
        )

        if cur.fetchone():
            valid_referrer = referrer

    cur.execute("""
        INSERT INTO users (user_id, points, referred_by)
        VALUES (?, 50, ?)
    """, (user_id, valid_referrer))

    if valid_referrer:
        cur.execute(
            "UPDATE users SET points = points + 20 WHERE user_id = ?",
            (valid_referrer,)
        )

    con.commit()
    con.close()

    return True


def create_order(user_id, service, description, payment_type, amount):
    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT INTO orders
        (user_id, service, description, payment_type,
         amount, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        service,
        description,
        payment_type,
        amount,
        "pending",
        datetime.now(timezone.utc).isoformat()
    ))

    order_id = cur.lastrowid

    con.commit()
    con.close()

    return order_id


def update_order(order_id, status):
    con = db()
    cur = con.cursor()

    cur.execute(
        "UPDATE orders SET status = ? WHERE id = ?",
        (status, order_id)
    )

    con.commit()
    con.close()


# ==========================================
# Magic Hour Video Engine
# ==========================================

def generate_video_sync(prompt, download_dir):
    """
    هذه الدالة تعمل خارج حلقة Telegram.
    لا تعِد إرسال الطلب تلقائياً عند حدوث خطأ.
    """

    if not MAGIC_HOUR_API_KEY:
        raise RuntimeError("Magic Hour API key is missing")

    client = Client(token=MAGIC_HOUR_API_KEY)

    result = client.v1.text_to_video.generate(
        end_seconds=VIDEO_DURATION,
        style={
            "prompt": prompt
        },
        aspect_ratio="16:9",
        audio=VIDEO_AUDIO,
        model=MODEL,
        name="Ali AI Video",
        resolution=RESOLUTION,
        wait_for_completion=True,
        download_outputs=True,
        download_directory=download_dir,
    )

    paths = getattr(result, "downloaded_paths", None)

    if not paths:
        raise RuntimeError("Magic Hour did not return a downloaded video")

    video_path = Path(paths[0])

    if not video_path.is_file():
        raise RuntimeError("Downloaded video file was not found")

    return str(video_path)


# ==========================================
# القوائم
# ==========================================

def main_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🎬 الخدمات",
                callback_data="services"
            )
        ],
        [
            InlineKeyboardButton(
                "🪙 نقاطي",
                callback_data="balance"
            ),
            InlineKeyboardButton(
                "🎁 الهدية اليومية",
                callback_data="daily"
            )
        ],
        [
            InlineKeyboardButton(
                "🔗 رابط الإحالة",
                callback_data="referral"
            )
        ],
        [
            InlineKeyboardButton(
                "👑 لوحة المالك",
                callback_data="admin"
            )
        ],
    ])


def services_keyboard():
    buttons = []

    for key, service in SERVICES.items():
        buttons.append([
            InlineKeyboardButton(
                service["name"],
                callback_data=f"service:{key}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "⬅️ القائمة الرئيسية",
            callback_data="home"
        )
    ])

    return InlineKeyboardMarkup(buttons)


# ==========================================
# بدء البوت
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    referrer = None

    if context.args:
        try:
            referrer = int(context.args[0])
        except ValueError:
            pass

    is_new = register_user(user.id, referrer)

    welcome = (
        "🎉 حصلت على 50 نقطة ترحيبية!"
        if is_new
        else "أهلاً بعودتك!"
    )

    await update.message.reply_text(
        f"مرحباً {user.first_name} في Ali AI Video Editor 🤖\n\n"
        f"{welcome}\n\n"
        "🎬 استوديو التصميم والمونتاج الخاص بك.",
        reply_markup=main_keyboard()
    )


# ==========================================
# الأزرار
# ==========================================

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "home":
        context.user_data.clear()

        await query.edit_message_text(
            "🏠 القائمة الرئيسية",
            reply_markup=main_keyboard()
        )
        return

    if data == "services":
        await query.edit_message_text(
            "🎬 اختر الخدمة التي تريدها:",
            reply_markup=services_keyboard()
        )
        return

    if data == "balance":
        points = get_user(user_id)

        await query.edit_message_text(
            f"🪙 رصيدك الحالي: {points} نقطة",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ رجوع",
                        callback_data="home"
                    )
                ]
            ])
        )
        return

    if data == "daily":
        con = db()
        cur = con.cursor()

        cur.execute(
            "SELECT last_daily FROM users WHERE user_id = ?",
            (user_id,)
        )

        row = cur.fetchone()
        today = datetime.now(timezone.utc).date().isoformat()

        if row and row[0] == today:
            message = "🎁 استلمت هديتك اليوم. ارجع غداً!"
        else:
            cur.execute("""
                UPDATE users
                SET points = points + 10, last_daily = ?
                WHERE user_id = ?
            """, (today, user_id))

            con.commit()
            message = "🎉 حصلت على 10 نقاط هدية!"

        con.close()

        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ رجوع",
                        callback_data="home"
                    )
                ]
            ])
        )
        return

    if data == "referral":
        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start={user_id}"

        await query.edit_message_text(
            "🔗 رابط الإحالة الخاص بك:\n\n"
            f"{link}\n\n"
            "🎁 تحصل على 20 نقطة عند تسجيل مستخدم جديد.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ رجوع",
                        callback_data="home"
                    )
                ]
            ])
        )
        return

    if data == "admin":
        if user_id != OWNER_ID:
            await query.edit_message_text(
                "⛔ هذه اللوحة خاصة بمالك البوت."
            )
            return

        con = db()
        cur = con.cursor()

        cur.execute("SELECT COUNT(*) FROM users")
        users_count = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM orders")
        orders_count = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(*) FROM orders WHERE status = 'pending'"
        )
        pending = cur.fetchone()[0]

        con.close()

        await query.edit_message_text(
            "👑 لوحة تحكم المالك\n\n"
            f"👥 المستخدمون: {users_count}\n"
            f"📦 الطلبات: {orders_count}\n"
            f"⏳ الطلبات المعلقة: {pending}\n\n"
            "🧪 إنتاج الفيديو التجريبي متاح للمالك فقط.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ رجوع",
                        callback_data="home"
                    )
                ]
            ])
        )
        return

    if data.startswith("service:"):
        key = data.split(":", 1)[1]

        if key not in SERVICES:
            return

        service = SERVICES[key]

        if user_id != OWNER_ID:
            await query.edit_message_text(
                "🛠️ الخدمات قيد التجهيز حالياً.\n"
                "لن يتم خصم نقاط أو نجوم منك.",
                reply_markup=main_keyboard()
            )
            return

        context.user_data.clear()
        context.user_data["selected_service"] = key
        context.user_data["waiting_description"] = True

        if key not in VIDEO_SERVICES:
            context.user_data["waiting_description"] = False

            await query.edit_message_text(
                "هذه الخدمة لا يدعمها محرك الفيديو الحالي.\n"
                "اختر صناعة الفيديو أو المشاهد السينمائية.",
                reply_markup=services_keyboard()
            )
            return

        await query.edit_message_text(
            f"👑 {service['name']}\n\n"
            "🧪 تجربة إنتاج فيديو حقيقية.\n"
            "المدة: 5 ثوانٍ.\n"
            "الجودة: 480p.\n"
            "الموديل: LTX-2.5.\n\n"
            "📝 أرسل وصف الفيديو الآن."
        )
        return


# ==========================================
# استقبال الوصف وإنتاج الفيديو
# ==========================================

async def receive_description(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not context.user_data.get("waiting_description"):
        return

    user_id = update.effective_user.id

    if user_id != OWNER_ID or not OWNER_TEST_ENABLED:
        context.user_data.clear()

        await update.message.reply_text(
            "الخدمة غير متاحة حالياً.",
            reply_markup=main_keyboard()
        )
        return

    description = (update.message.text or "").strip()

    if len(description) < 3:
        await update.message.reply_text(
            "اكتب وصفاً أوضح من فضلك."
        )
        return

    if len(description) > 2000:
        await update.message.reply_text(
            "الوصف طويل جداً. اختصره إلى 2000 حرف."
        )
        return

    key = context.user_data.get("selected_service")

    if key not in VIDEO_SERVICES:
        context.user_data.clear()

        await update.message.reply_text(
            "هذه الخدمة غير مدعومة بمحرك الفيديو."
        )
        return

    if not MAGIC_HOUR_API_KEY:
        context.user_data.clear()

        await update.message.reply_text(
            "⚠️ مفتاح Magic Hour غير موجود في إعدادات الاستضافة."
        )
        return

    order_id = create_order(
        user_id,
        key,
        description,
        "owner_test",
        0
    )

    context.user_data.clear()

    await update.message.reply_text(
        f"🎬 بدأ تجهيز الفيديو!\n"
        f"رقم الطلب: {order_id}\n"
        f"الموديل: LTX-2.5\n"
        f"الجودة: 480p\n"
        f"المدة: 5 ثوانٍ\n\n"
        "قد يستغرق الإنتاج بعض الوقت."
    )

    try:
        with tempfile.TemporaryDirectory() as temp_dir:

            video_path = await asyncio.to_thread(
                generate_video_sync,
                description,
                temp_dir
            )

            with open(video_path, "rb") as video_file:
                await update.message.reply_video(
                    video=video_file,
                    caption=(
                        "🎉 تم إنتاج الفيديو بنجاح!\n"
                        f"رقم الطلب: {order_id}\n"
                        "Ali AI Video Editor 🤖"
                    ),
                    read_timeout=180,
                    write_timeout=180,
                    connect_timeout=30,
                )

        update_order(order_id, "completed")

    except Exception:
        logger.exception(
            "Video generation failed for order %s",
            order_id
        )

        update_order(order_id, "failed")

        await update.message.reply_text(
            "⚠️ تعذر إكمال إنتاج الفيديو.\n"
            f"رقم الطلب: {order_id}\n\n"
            "راجع سجل FadeHost لمعرفة سبب الخطأ.\n"
            "لم يتم خصم نقاط من حسابك."
        )


# ==========================================
# تشغيل البوت
# ==========================================

def main():
    if not TOKEN:
        raise RuntimeError(
            "لم يتم العثور على TELEGRAM_BOT_TOKEN."
        )

    if not MAGIC_HOUR_API_KEY:
        raise RuntimeError(
            "لم يتم العثور على MAGIC_HOUR_API_KEY."
        )

    init_db()

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(CallbackQueryHandler(buttons))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            receive_description
        )
    )

    logger.info("Ali AI Video Editor is running...")

    app.run_polling()


if __name__ == "__main__":
    main()
