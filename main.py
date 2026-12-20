import os
import sqlite3
import logging
import secrets
from datetime import datetime, timezone

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    ContextTypes,
    filters,
)

# ==========================================
# Ali AI Video Editor
# ==========================================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OWNER_ID = 9028652069
DB_NAME = "ali_video.db"

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==========================================
# الخدمات والأسعار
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

# لا تفعّلها قبل ربط خدمات الإنتاج الحقيقية.
PRODUCTION_ENABLED = False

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

    cur.execute(
        """
        INSERT INTO users (user_id, points, referred_by)
        VALUES (?, 50, ?)
        """,
        (user_id, valid_referrer)
    )

    if valid_referrer:
        cur.execute(
            "UPDATE users SET points = points + 20 WHERE user_id = ?",
            (valid_referrer,)
        )

    con.commit()
    con.close()
    return True


def change_points(user_id, amount):
    con = db()
    cur = con.cursor()

    cur.execute(
        "UPDATE users SET points = points + ? WHERE user_id = ?",
        (amount, user_id)
    )

    con.commit()
    con.close()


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


# ==========================================
# القوائم
# ==========================================

def main_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎬 الخدمات", callback_data="services"),
        ],
        [
            InlineKeyboardButton("🪙 نقاطي", callback_data="balance"),
            InlineKeyboardButton("🎁 الهدية اليومية", callback_data="daily"),
        ],
        [
            InlineKeyboardButton("🔗 رابط الإحالة", callback_data="referral"),
        ],
        [
            InlineKeyboardButton("👑 لوحة المالك", callback_data="admin"),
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
        InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="home")
    ])

    return InlineKeyboardMarkup(buttons)


def payment_keyboard(service_key):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🪙 الدفع بالنقاط",
                callback_data=f"paypoints:{service_key}"
            )
        ],
        [
            InlineKeyboardButton(
                "⭐ الدفع بالنجوم",
                callback_data=f"paystars:{service_key}"
            )
        ],
        [
            InlineKeyboardButton("⬅️ رجوع", callback_data="services")
        ]
    ])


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

    if is_new:
        welcome = "🎉 حصلت على 50 نقطة ترحيبية!"
    else:
        welcome = "أهلاً بعودتك!"

    await update.message.reply_text(
        f"مرحباً {user.first_name} في Ali AI Video Editor 🤖\n\n"
        f"{welcome}\n\n"
        "🎬 استوديو التصميم والمونتاج الخاص بك.",
        reply_markup=main_keyboard()
    )


# ==========================================
# معالجة الأزرار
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
            f"🪙 رصيدك الحالي: {points} نقطة\n\n"
            "⭐ النجوم رصيد دفع منفصل عن النقاط.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ رجوع", callback_data="home")]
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
            message = "🎁 استلمت هديتك اليومية اليوم. ارجع غداً!"
        else:
            cur.execute(
                """
                UPDATE users
                SET points = points + 10, last_daily = ?
                WHERE user_id = ?
                """,
                (today, user_id)
            )
            con.commit()
            message = "🎉 حصلت على 10 نقاط هدية!"

        con.close()

        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ رجوع", callback_data="home")]
            ])
        )
        return

    if data == "referral":
        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start={user_id}"

        await query.edit_message_text(
            "🔗 رابط الإحالة الخاص بك:\n\n"
            f"{link}\n\n"
            "🎁 تحصل على 20 نقطة عند تسجيل مستخدم جديد من رابطك.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ رجوع", callback_data="home")]
            ])
        )
        return

    if data == "admin":
        if user_id != OWNER_ID:
            await query.edit_message_text("⛔ هذه اللوحة خاصة بمالك البوت.")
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
            "جميع خدمات المالك مجانية.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ رجوع", callback_data="home")]
            ])
        )
        return

    if data.startswith("service:"):
        key = data.split(":", 1)[1]

        if key not in SERVICES:
            return

        service = SERVICES[key]

        # إعفاء المالك من الدفع: لا نعرض الأسعار أو خيارات الدفع له.
        if user_id == OWNER_ID:
            context.user_data["selected_service"] = key
            context.user_data["payment_method"] = "owner_free"
            context.user_data["waiting_description"] = True
            await query.edit_message_text(
                f"👑 {service['name']}\n\n"
                "هذه الخدمة مجانية لك بصفتك مالك البوت.\n"
                "📝 أرسل وصف طلبك الآن."
            )
            return

        await query.edit_message_text(
            f"{service['name']}\n\n"
            f"🪙 السعر: {service['points']} نقطة\n"
            f"⭐ السعر: {service['stars']} نجمة\n\n"
            "اختر طريقة الدفع:",
            reply_markup=payment_keyboard(key)
        )
        return

    if data.startswith("paypoints:") or data.startswith("paystars:"):
        method, key = data.split(":", 1)

        if key not in SERVICES:
            return

        if not PRODUCTION_ENABLED:
            await query.edit_message_text(
                "🛠️ هذه الخدمة قيد التجهيز حالياً.\n\n"
                "لن يتم خصم نقاط أو نجوم حتى يتم ربط خدمة الإنتاج الحقيقية."
            )
            return

        context.user_data["selected_service"] = key
        context.user_data["payment_method"] = method

        if user_id == OWNER_ID:
            context.user_data["waiting_description"] = True
            await query.edit_message_text(
                "👑 حساب المالك: الخدمة مجانية.\n\n"
                "أرسل وصف طلبك الآن."
            )
            return

        service = SERVICES[key]

        if method == "paypoints":
            price = service["points"]
            balance = get_user(user_id)

            if balance < price:
                await query.edit_message_text(
                    f"رصيدك غير كافٍ.\n"
                    f"السعر: {price} نقطة\n"
                    f"رصيدك: {balance} نقطة"
                )
                return

        else:
            price = service["stars"]

        context.user_data["waiting_description"] = True

        await query.edit_message_text(
            "📝 أرسل وصف الخدمة التي تريد تنفيذها.\n\n"
            "مثال: أريد لوغو أنمي باسم Ali."
        )
        return


# ==========================================
# استقبال وصف الخدمة
# ==========================================

async def receive_description(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not context.user_data.get("waiting_description"):
        return

    user_id = update.effective_user.id
    description = update.message.text.strip()

    if len(description) < 3:
        await update.message.reply_text("اكتب وصفاً أوضح من فضلك.")
        return

    key = context.user_data.get("selected_service")
    method = context.user_data.get("payment_method")

    if key not in SERVICES:
        context.user_data.clear()
        await update.message.reply_text("انتهت الجلسة. ابدأ من جديد.")
        return

    service = SERVICES[key]

    if user_id == OWNER_ID:
        order_id = create_order(
            user_id, key, description, "owner_free", 0
        )

        context.user_data.clear()

        await update.message.reply_text(
            f"👑 تم تسجيل طلبك المجاني رقم {order_id}.\n"
            "سيتم تنفيذه بعد ربط خدمة الإنتاج.",
            reply_markup=main_keyboard()
        )
        return

    if not PRODUCTION_ENABLED:
        context.user_data.clear()
        await update.message.reply_text(
            "الخدمة غير جاهزة بعد، لذلك لم يتم خصم أي رصيد.",
            reply_markup=main_keyboard()
        )
        return

    if method == "paypoints":
        price = service["points"]
        balance = get_user(user_id)

        if balance < price:
            context.user_data.clear()
            await update.message.reply_text(
                "رصيد النقاط غير كافٍ.",
                reply_markup=main_keyboard()
            )
            return

        change_points(user_id, -price)

        order_id = create_order(
            user_id, key, description, "points", price
        )

        context.user_data.clear()

        await update.message.reply_text(
            f"تم تسجيل الطلب رقم {order_id}.\n"
            "سيتم إرساله إلى نظام الإنتاج.",
            reply_markup=main_keyboard()
        )
        return

    if method == "paystars":
        price = service["stars"]
        order_id = create_order(
            user_id, key, description, "stars", price
        )

        payload = f"ali-order-{order_id}-{secrets.token_hex(8)}"

        context.user_data.clear()

        context.bot_data.setdefault("star_orders", {})
        context.bot_data["star_orders"][payload] = order_id

        await context.bot.send_invoice(
            chat_id=user_id,
            title=service["name"][:32],
            description=description[:255],
            payload=payload,
            currency="XTR",
            prices=[LabeledPrice("الخدمة", price)],
            provider_token=""
        )

        return


# ==========================================
# Telegram Stars
# ==========================================

async def precheckout(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.pre_checkout_query
    payload = query.invoice_payload

    order_id = context.bot_data.get(
        "star_orders", {}
    ).get(payload)

    if not order_id:
        await query.answer(
            ok=False,
            error_message="الطلب غير صالح أو انتهت صلاحيته."
        )
        return

    await query.answer(ok=True)


async def successful_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    payment = update.message.successful_payment
    user_id = update.effective_user.id

    payload = payment.invoice_payload
    order_id = context.bot_data.get(
        "star_orders", {}
    ).get(payload)

    if not order_id:
        await update.message.reply_text(
            "تم استلام إشعار الدفع، لكن تعذر مطابقة الطلب. تواصل مع الدعم."
        )
        return

    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT status FROM orders WHERE id = ? AND user_id = ?",
        (order_id, user_id)
    )
    row = cur.fetchone()

    if not row or row[0] != "pending":
        con.close()
        await update.message.reply_text(
            "تمت معالجة هذا الطلب سابقاً أو أنه غير صالح."
        )
        return

    cur.execute(
        """
        INSERT OR IGNORE INTO payments
        (charge_id, user_id, order_id, stars, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            payment.telegram_payment_charge_id,
            user_id,
            order_id,
            payment.total_amount,
            datetime.now(timezone.utc).isoformat()
        )
    )

    cur.execute(
        "UPDATE orders SET status = 'paid' WHERE id = ?",
        (order_id,)
    )

    con.commit()
    con.close()

    context.bot_data.get("star_orders", {}).pop(payload, None)

    await update.message.reply_text(
        f"⭐ تم تأكيد دفع {payment.total_amount} نجمة.\n"
        f"رقم طلبك: {order_id}\n"
        "سيتم تنفيذ الخدمة بعد توفر محرك الإنتاج.",
        reply_markup=main_keyboard()
    )


# ==========================================
# تشغيل البوت
# ==========================================

def main():
    if not TOKEN:
        raise RuntimeError(
            "لم يتم العثور على TELEGRAM_BOT_TOKEN في Secrets."
        )

    init_db()

    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(CallbackQueryHandler(buttons))

    app.add_handler(
        PreCheckoutQueryHandler(precheckout)
    )

    app.add_handler(
        MessageHandler(
            filters.SUCCESSFUL_PAYMENT,
            successful_payment
        )
    )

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
