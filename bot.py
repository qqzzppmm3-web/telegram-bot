"""
بوت تيليجرام لتنزيل الفيديوهات
Telegram Video Downloader Bot
================================
الاعتمادات / Dependencies:
    pip install python-telegram-bot yt-dlp

التشغيل / Run:
    # Windows PowerShell:
    $env:BOT_TOKEN="ضع_رمزك_هنا"
    python bot.py

    # Linux / macOS:
    export BOT_TOKEN="ضع_رمزك_هنا"
    python bot.py
"""

import os
import asyncio
import shutil
import tempfile

from pathlib import Path
from urllib.parse import urlparse

from yt_dlp import YoutubeDL
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ─── إعدادات البوت / Bot Configuration ──────────────────────────────────────

# رمز البوت — يُقرأ من متغير البيئة (لا تضع رمزك مباشرة في الكود)
# Bot token — read from environment variable (never hardcode it)
TOKEN = os.getenv("BOT_TOKEN")

# الحد الأقصى لحجم الفيديو (بالبايت) — 45 ميغابايت لتجنب فشل الإرسال
# Max file size in bytes — 45 MB to stay under Telegram's 50 MB Bot API limit
MAX_SIZE = 45 * 1024 * 1024

# المنصات المدعومة / Supported platforms
ALLOWED_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "tiktok.com",
    "instagram.com",
    "facebook.com",
    "fb.watch",
    "x.com",
    "twitter.com",
)

# خيارات الجودة المتاحة للمستخدم / Quality options presented to user
QUALITY_OPTIONS = {
    "best":  ("أفضل جودة 🏆",   "bestvideo[height<=1080]+bestaudio/best[height<=1080]"),
    "720p":  ("جودة عالية 720p", "bestvideo[height<=720]+bestaudio/best[height<=720]"),
    "360p":  ("جودة متوسطة 360p","bestvideo[height<=360]+bestaudio/best[height<=360]"),
    "audio": ("صوت فقط 🎵",      "bestaudio"),
}

# ─── مساعدات / Helpers ───────────────────────────────────────────────────────

def is_supported_url(url: str) -> bool:
    """
    تتحقق مما إذا كان الرابط من إحدى المنصات المدعومة وأنه HTTPS.
    Returns True if the URL belongs to a supported platform over HTTPS.
    """
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
        return parsed.scheme == "https" and any(
            host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS
        )
    except ValueError:
        return False


def download_video(url: str, quality_key: str) -> tuple[Path, Path, str]:
    """
    تنزيل الفيديو باستخدام yt-dlp وإعادة المسار والعنوان.
    Download the video using yt-dlp; returns (temp_folder, file_path, title).
    تُرفع استثناءات عند الفشل / Raises exceptions on failure.
    """
    folder = Path(tempfile.mkdtemp(prefix="tgbot_"))

    # اختيار صيغة التنزيل بناءً على الجودة المطلوبة
    # Choose format string based on selected quality
    fmt_string = QUALITY_OPTIONS[quality_key][1]

    # للصوت نضيف ffmpeg postprocessor لتحويله إلى mp3
    # For audio-only, add a postprocessor to convert to mp3
    postprocessors = []
    if quality_key == "audio":
        postprocessors = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]

    options = {
        "format": fmt_string,
        "outtmpl": str(folder / "%(id)s.%(ext)s"),
        "noplaylist": True,            # تجاهل قوائم التشغيل / ignore playlists
        "max_filesize": MAX_SIZE,      # الحد الأقصى للحجم / size cap
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 25,
        "retries": 2,
        "postprocessors": postprocessors,
        # دمج الفيديو والصوت عند الحاجة (يتطلب ffmpeg) / merge video+audio
        "merge_output_format": "mp4",
    }

    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            file_path = Path(ydl.prepare_filename(info))

        # إذا لم يُعثر على الملف بالاسم المتوقع، نبحث في المجلد المؤقت
        # Fallback: find any downloaded file in the temp folder
        if not file_path.is_file():
            files = sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
            files = [p for p in files if p.is_file()]
            if not files:
                raise RuntimeError("لم يُعثر على ملف الفيديو / No video file found")
            file_path = files[0]

        if file_path.stat().st_size > MAX_SIZE:
            raise ValueError("حجم الفيديو يتجاوز الحد المسموح / Video exceeds size limit")

        title = info.get("title", "فيديو")
        return folder, file_path, title

    except Exception:
        # تنظيف المجلد المؤقت عند الفشل / Clean up temp folder on error
        shutil.rmtree(folder, ignore_errors=True)
        raise

# ─── معالجات الأوامر / Command Handlers ─────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    يُعرض عند /start — يرحب بالمستخدم ويشرح كيفية الاستخدام.
    Shown on /start — welcomes the user and explains usage.
    """
    text = (
        "👋 أهلاً! أنا بوت تنزيل الفيديوهات.\n\n"
        "📌 *كيف تستخدمني؟*\n"
        "أرسل رابط فيديو من إحدى المنصات المدعومة وسأحمّله لك مباشرةً.\n\n"
        "✅ *المنصات المدعومة:*\n"
        "YouTube • TikTok • Instagram • Facebook • X (Twitter)\n\n"
        "⚠️ الحد الأقصى لحجم الملف: *45 ميغابايت*\n"
        "📂 يُرسل الفيديو مباشرة داخل المحادثة."
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /help — يعرض قائمة الأوامر المتاحة.
    /help — shows available commands.
    """
    text = (
        "🤖 *أوامر البوت:*\n\n"
        "/start — الترحيب وشرح الاستخدام\n"
        "/help  — هذه القائمة\n\n"
        "لبدء التنزيل: أرسل رابط الفيديو مباشرةً."
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    يستقبل الرسالة النصية ويتحقق إذا كانت رابطاً مدعوماً،
    ثم يعرض أزرار اختيار الجودة.
    Receives a text message, validates the URL, then shows quality buttons.
    """
    url = update.message.text.strip()

    if not is_supported_url(url):
        await update.message.reply_text(
            "❌ الرابط غير مدعوم.\n"
            "يرجى إرسال رابط من YouTube أو TikTok أو Instagram أو Facebook أو X."
        )
        return

    # حفظ الرابط في بيانات المستخدم المؤقتة
    # Store URL in user's temporary context data
    context.user_data["pending_url"] = url

    # بناء أزرار الجودة / Build quality inline buttons
    buttons = [
        [InlineKeyboardButton(label, callback_data=f"dl:{key}")]
        for key, (label, _) in QUALITY_OPTIONS.items()
    ]
    keyboard = InlineKeyboardMarkup(buttons)

    await update.message.reply_text(
        "🎬 تم التعرف على الرابط!\nاختر جودة التنزيل:",
        reply_markup=keyboard,
    )


async def handle_quality_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    يستقبل اختيار الجودة من الأزرار ثم يبدأ التنزيل.
    Receives the quality button callback and starts the download.
    """
    query = update.callback_query
    await query.answer()  # إخفاء حالة الانتظار / dismiss loading state

    # استخراج مفتاح الجودة من بيانات الزر / Extract quality key from callback data
    _, quality_key = query.data.split(":", 1)

    url = context.user_data.get("pending_url")
    if not url:
        await query.edit_message_text("⏰ انتهت صلاحية الجلسة. أرسل الرابط مجدداً.")
        return

    quality_label = QUALITY_OPTIONS[quality_key][0]
    status_msg = await query.edit_message_text(
        f"⏳ جاري التنزيل بجودة *{quality_label}*...\nقد يستغرق هذا بضع ثوانٍ.",
        parse_mode="Markdown",
    )

    folder = None
    try:
        # التنزيل في خيط منفصل لتجنب تعطيل حلقة الحدث
        # Run download in a thread pool to avoid blocking the event loop
        folder, file_path, title = await asyncio.to_thread(
            download_video, url, quality_key
        )

        # إرسال الملف بالنوع المناسب / Send file with appropriate type
        with file_path.open("rb") as media:
            caption = f"📌 {title[:900]}"

            if quality_key == "audio":
                # إرسال كملف صوتي / Send as audio
                await query.message.reply_audio(audio=media, caption=caption)
            elif file_path.suffix.lower() == ".mp4":
                # إرسال كفيديو مع دعم بث التشغيل / Send as streamable video
                await query.message.reply_video(video=media, caption=caption)
            else:
                # إرسال كملف عام / Send as document fallback
                await query.message.reply_document(document=media, caption=caption)

        await status_msg.edit_text("✅ تم الإرسال بنجاح!")

    except ValueError as e:
        # خطأ في الحجم / Size error
        await status_msg.edit_text(
            f"⚠️ {e}\nجرّب جودة أقل مثل 360p."
        )
    except Exception:
        await status_msg.edit_text(
            "❌ تعذّر التنزيل.\n"
            "قد يكون الرابط خاصاً أو المنصة قيّدت الوصول.\n"
            "جرّب جودة أقل أو رابطاً آخر."
        )
    finally:
        # تنظيف الملفات المؤقتة دائماً / Always clean up temp files
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        # مسح الرابط المحفوظ بعد التنزيل / Clear stored URL
        context.user_data.pop("pending_url", None)

# ─── نقطة الدخول / Entry Point ───────────────────────────────────────────────

def main():
    if not TOKEN:
        raise RuntimeError(
            "BOT_TOKEN غير موجود!\n"
            "أضف رمز البوت كمتغير بيئة:\n"
            "  Windows: $env:BOT_TOKEN='رمزك_هنا'\n"
            "  Linux:   export BOT_TOKEN='رمزك_هنا'"
        )

    # بناء التطبيق / Build the application
    app = Application.builder().token(TOKEN).build()

    # تسجيل المعالجات / Register handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))

    # معالج الروابط النصية / Text link handler (non-command messages)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))

    # معالج أزرار الجودة / Quality button callback handler
    app.add_handler(CallbackQueryHandler(handle_quality_callback, pattern=r"^dl:"))

    print("✅ البوت يعمل الآن... / Bot is running...")
    print("اضغط Ctrl+C للإيقاف / Press Ctrl+C to stop")

    # بدء الاستطلاع / Start polling for updates
    app.run_polling(poll_interval=1.0)


if __name__ == "__main__":
    main()
