import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ទាញយកព័ត៌មានសម្ងាត់ពី Render Environment Variables (សុវត្ថិភាព ១០០%)
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
QR_FILE_ID = os.environ.get("QR_FILE_ID", "")

user_usage = {}
vip_users = set()

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

def run_web_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()

def ask_groq(text):
    url = "https://groq.com"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    data = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {
                "role": "system",
                "content": "អ្នកគឺជាជំនួយការ AI ដ៏ឆ្លាតវៃ និងរួសរាយរាក់ទាក់។ សូមឆ្លើយសំណួរគ្រប់យ៉ាងជាភាសាខ្មែរឱ្យបានច្បាស់លាស់ និងត្រឹមត្រូវ។",
            },
            {"role": "user", "content": text},
        ],
    }
    try:
        res = requests.post(url, headers=headers, json=data, timeout=30)
        if res.status_code == 200:
            return res.json()["choices"][0]["message"]["content"]
        return "ប្រព័ន្ធកំពុងរវល់ សូមព្យាយាមម្តងទៀត!"
    except Exception:
        return "មានបញ្ហាការតភ្ជាប់ សូមព្យាយាមម្តងទៀត!"

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in vip_users:
        count = user_usage.get(user_id, 0)
        if count >= 10:
            keyboard = [[InlineKeyboardButton("💳 ទូទាត់ប្រាក់ ($3.00 / ខែ)", callback_data="show_qr")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(
                "🔒 **អ្នកបានប្រើប្រាស់សាកល្បងអស់ ១០ ដងហើយ!**\n\n"
                "សូមចុចប៊ូតុងខាងក្រោមដើម្បីទទួលយក QR Code ទូទាត់ប្រាក់ និងបន្តប្រើប្រាស់គ្មានដែនកំណត់៖",
                reply_markup=reply_markup,
                parse_mode="Markdown",
            )
            return
        user_usage[user_id] = count + 1

    reply = ask_groq(update.message.text)
    if user_id not in vip_users:
        reply += f"\n\n*(សាកល្បង៖ {user_usage[user_id]}/10 ដង)*"
    await update.message.reply_text(reply)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "show_qr":
        if not QR_FILE_ID:
            await query.message.reply_text("⚠️ Admin មិនទាន់បានដំឡើង QR Code នៅឡើយទេ!")
            return
        caption_msg = (
            "🏦 **ACLEDA Bank QR Payment**\n"
            "💵 ចំនួនទឹកប្រាក់៖ **$3.00 / ខែ**\n\n"
            "📌 **របៀបបញ្ជាក់ការបង់ប្រាក់៖**\n"
            "បន្ទាប់ពីស្កេនបង់ប្រាក់រួច សូម **ផ្ញើរូបភាពវិក្កយបត្រ (Screenshot)** ចូលក្នុងឆាតនេះផ្ទាល់ ប្រព័ន្ធនឹងបញ្ជូនទៅ Admin ដើម្បីបើកដំណើរការជូនអ្នកភ្លាមៗ!"
        )
        await query.message.reply_photo(
            photo=QR_FILE_ID, caption=caption_msg, parse_mode="Markdown"
        )

    elif query.data.startswith("approve_"):
        if query.from_user.id == ADMIN_ID:
            target_id = int(query.data.split("_")[1])
            vip_users.add(target_id)
            await query.edit_message_caption(
                caption=f"✅ **បានអនុម័ត VIP រួចរាល់សម្រាប់ ID:** `{target_id}`",
                parse_mode="Markdown",
            )
            await context.bot.send_message(
                chat_id=target_id,
                text="🎉 **អបអរសាទរ! ការទូទាត់របស់អ្នកត្រូវបានអនុម័តហើយ។**\nឥឡូវនេះអ្នកអាចប្រើប្រាស់ AI Bot បានដោយគ្មានដែនកំណត់!",
                parse_mode="Markdown",
            )

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    photo_file_id = update.message.photo[-1].file_id

    if user.id == ADMIN_ID:
        await update.message.reply_text(
            f"🔑 **File ID របស់រូបភាពនេះគឺ៖**\n`{photo_file_id}`\n\n(សូមចម្លងកូដខាងលើទៅដាក់ក្នុង QR_FILE_ID លើ Render)",
            parse_mode="Markdown",
        )
        return

    keyboard = [[InlineKeyboardButton("✅ អនុម័ត VIP ឱ្យភ្ញៀវនេះ", callback_data=f"approve_{user.id}")]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    admin_caption = (
        f"💰 **មានវិក្កយបត្របង់ប្រាក់ថ្មី!**\n"
        f"👤 ឈ្មោះ៖ {user.full_name} (@{user.username or 'គ្មាន'})\n"
        f"🆔 User ID៖ `{user.id}`"
    )
    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=photo_file_id,
        caption=admin_caption,
        reply_markup=reply_markup,
        parse_mode="Markdown",
    )
    await update.message.reply_text(
        "📩 **វិក្កយបត្ររបស់អ្នកត្រូវបានបញ្ជូនទៅកាន់ Admin រួចរាល់ហើយ!**\nសូមរង់ចាំការពិនិត្យ និងអនុម័តបន្តិច..."
    )

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(CallbackQueryHandler(button_handler))
    print("Groq AI Bot កំពុងដំណើរការ...")
    app.run_polling()
