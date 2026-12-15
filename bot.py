import io
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from gtts import gTTS
import requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
QR_FILE_ID = os.environ.get("QR_FILE_ID", "")

FREE_LIMIT = 30

user_usage = {}
user_tiers = {}
pending_plan = {}

PLANS = {
    "weak": {
        "name": "🥉 កម្រិតខ្សោយ (៥០០៛)",
        "price": "500៛",
        "model": "llama-3.1-8b-instant",
        "prompt": "អ្នកគឺជាជំនួយការ AI កម្រិតមូលដ្ឋាន។ សូមឆ្លើយសំណួរជាភាសាខ្មែរឱ្យខ្លីៗ សាមញ្ញ និងងាយយល់។",
        "voice": False,
        "desc": "• ឆ្លើយសំណួរទូទៅរហ័ស\n• អត្ថបទខ្លីៗ ងាយយល់",
    },
    "medium": {
        "name": "🥈 កម្រិតមធ្យម (២,៥០០៛)",
        "price": "2,500៛",
        "model": "llama-3.1-8b-instant",
        "prompt": "អ្នកគឺជាជំនួយការ AI កម្រិតមធ្យម។ សូមឆ្លើយសំណួរជាភាសាខ្មែរឱ្យមានភាពច្បាស់លាស់ និងក្បោះក្បាយល្មម។",
        "voice": False,
        "desc": "• ឆ្លើយសំណួរបានក្បោះក្បាយ\n• ជួយសរសេរអត្ថបទ និងបកប្រែ",
    },
    "good": {
        "name": "🥇 កម្រិតល្អ (៤,០០០៛)",
        "price": "4,000៛",
        "model": "llama-3.3-70b-versatile",
        "prompt": "អ្នកគឺជាជំនួយការ AI ឆ្លាតវៃកម្រិតល្អ។ សូមឆ្លើយសំណួរជាភាសាខ្មែរយ៉ាងស៊ីជម្រៅ មានហេតុផល និងរៀបចំជាចំណុចស្អាតបាត។",
        "voice": False,
        "desc": "• ប្រើខួរក្បាល AI ធំ (70B)\n• វិភាគស៊ីជម្រៅ និងសរសេរ Content ល្អ",
    },
    "strong": {
        "name": "💎 កម្រិតខ្លាំង (១០,០០០៛)",
        "price": "10,000៛",
        "model": "llama-3.3-70b-versatile",
        "prompt": "អ្នកគឺជាអ្នកជំនាញ AI កម្រិតខ្ពស់។ សូមឆ្លើយសំណួរជាភាសាខ្មែរប្រកបដោយវិជ្ជាជីវៈ លម្អិត មានដំណោះស្រាយច្បាស់លាស់ និងគួរសមបំផុត។",
        "voice": True,
        "desc": "• ខួរក្បាល AI កម្រិតខ្ពស់បំផុត\n• 🎙️ មានមុខងារអានចម្លើយជាសំឡេង (Voice)",
    },
    "super": {
        "name": "👑 កម្រិតខ្លាំងណាស់ (១២,០០០៛)",
        "price": "12,000៛",
        "model": "llama-3.3-70b-versatile",
        "prompt": "អ្នកគឺជាកំពូលជំនួយការ AI លំដាប់ VIP។ សូមឆ្លើយសំណួរជាភាសាខ្មែរយ៉ាងល្អឥតខ្ចោះ មានគំនិតច្នៃប្រឌិតខ្ពស់ ផ្តល់យោបល់បែបយុទ្ធសាស្ត្រ និងប្រើភាសាទាក់ទាញបំផុត។",
        "voice": True,
        "desc": "• កំពូល AI ឆ្លាតបំផុត (VIP Ultimate)\n• 🎙️ មានសារជាសំឡេង (Voice)\n• 🚀 អាទិភាពឆ្លើយតបលឿនបំផុត",
    },
}


class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")


def run_web_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    server.serve_forever()


def ask_groq(text, tier_key="free"):
    url = "https://groq.com"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    if tier_key in PLANS:
        model = PLANS[tier_key]["model"]
        sys_prompt = PLANS[tier_key]["prompt"]
    else:
        model = "llama-3.1-8b-instant"
        sys_prompt = "អ្នកគឺជាជំនួយការ AI ។ សូមឆ្លើយសំណួរជាភាសាខ្មែរឱ្យខ្លីៗ និងងាយយល់។"

    data = {
        "model": model,
        "messages": [
            {"role": "system", "content": sys_prompt},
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


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    tier = user_tiers.get(user.id)
    status_text = PLANS[tier]["name"] if tier else f"🆓 សាកល្បងឥតគិតថ្លៃ ({FREE_LIMIT} ដង)"

    welcome_msg = (
        f"✨ **សួស្តី {user.first_name}! ស្វាគមន៍មកកាន់ប្រព័ន្ធ AI ឆ្លាតវៃ** ✨\n\n"
        "🤖 ខ្ញុំអាចជួយអ្នកសរសេរអត្ថបទ បកប្រែ ដោះស្រាយលំហាត់ ផ្តល់យោបល់អាជីវកម្ម និងបំប្លែងអក្សរទៅជាសំឡេង!\n\n"
        f"📊 **គណនីបច្ចុប្បន្ន៖** {status_text}\n"
        "👇 *សូមវាយសំណួររបស់អ្នកខាងក្រោម ឬចុចម៉ឺនុយដើម្បីដំឡើងកម្រិត៖*"
    )
    keyboard = [
        [InlineKeyboardButton("💎 មើលកញ្ចប់តម្លៃ VIP ទាំងអស់", callback_data="menu_plans")],
        [InlineKeyboardButton("ℹ️ របៀបប្រើប្រាស់", callback_data="menu_help")],
    ]
    await update.message.reply_text(
        welcome_msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
    )


def get_plans_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🥉 កម្រិតខ្សោយ - ៥០០៛", callback_data="select_weak")],
        [InlineKeyboardButton("🥈 កម្រិតមធ្យម - ២,៥០០៛", callback_data="select_medium")],
        [InlineKeyboardButton("🥇 កម្រិតល្អ - ៤,០០០៛", callback_data="select_good")],
        [InlineKeyboardButton("💎 កម្រិតខ្លាំង - ១០,០០០៛ (+Voice)", callback_data="select_strong")],
        [InlineKeyboardButton("👑 កម្រិតខ្លាំងណាស់ - ១២,០០០៛ (+VIP)", callback_data="select_super")],
    ])


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    tier = user_tiers.get(user_id)

    if not tier:
        count = user_usage.get(user_id, 0)
        if count >= FREE_LIMIT:
            await update.message.reply_text(
                f"🔒 **អ្នកបានប្រើប្រាស់សាកល្បងអស់ {FREE_LIMIT} ដងហើយ!**\n\n"
                "សូមជ្រើសរើសកញ្ចប់ VIP ណាមួយខាងក្រោម ដើម្បីបន្តប្រើប្រាស់ជាមួយមុខងារពិសេសៗ៖",
                reply_markup=get_plans_keyboard(),
                parse_mode="Markdown",
            )
            return
        user_usage[user_id] = count + 1

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    reply = ask_groq(update.message.text, tier or "free")

    if not tier:
        reply += f"\n\n━━━━━━━━━━━━━━\n🆓 *សាកល្បង៖ {user_usage[user_id]}/{FREE_LIMIT} ដង* | វាយ /start ដើម្បីទិញ VIP"

    await update.message.reply_text(reply)

    if tier in PLANS and PLANS[tier]["voice"]:
        try:
            await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="record_voice")
            tts = gTTS(text=reply[:400], lang="km")
            voice_fp = io.BytesIO()
            tts.write_to_fp(voice_fp)
            voice_fp.seek(0)
            await update.message.reply_voice(voice=voice_fp, caption="🎙️ សារជាសំឡេង VIP")
        except Exception:
            pass


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "menu_plans":
        text = (
            "💎 **តារាងតម្លៃ និងមុខងារ AI ទាំង ៥ កម្រិត**\n\n"
            "🥉 **កម្រិតខ្សោយ (៥០០៛)**៖ ឆ្លើយរហ័ស ខ្លីៗ\n"
            "🥈 **កម្រិតមធ្យម (២,៥០០៛)**៖ ឆ្លើយក្បោះក្បាយ សរសេរអត្ថបទ\n"
            "🥇 **កម្រិតល្អ (៤,០០០៛)**៖ ខួរក្បាល AI ធំ វិភាគស៊ីជម្រៅ\n"
            "💎 **កម្រិតខ្លាំង (១០,០០០៛)**៖ AI ជំនាញខ្ពស់ + 🎙️ **Voice Text**\n"
            "👑 **កម្រិតខ្លាំងណាស់ (១២,០០០៛)**៖ កំពូល AI + 🎙️ **Voice** + មុខងារ VIP ពេញលេញ\n\n"
            "👇 *សូមចុចជ្រើសរើសកម្រិតដែលអ្នកចង់បានខាងក្រោម៖*"
        )
        await query.message.reply_text(text, reply_markup=get_plans_keyboard(), parse_mode="Markdown")

    elif data == "menu_help":
        await query.message.reply_text(
            "📖 **របៀបប្រើប្រាស់៖**\n"
            f"1. អ្នកអាចសាកល្បងសួរសំណួរបាន {FREE_LIMIT} ដងដោយឥតគិតថ្លៃ។\n"
            "2. ចុច /start រួចរើសយក **មើលកញ្ចប់តម្លៃ VIP** ដើម្បីទិញកម្រិតដែលអ្នកពេញចិត្ត។\n"
            "3. បន្ទាប់ពីស្កេន QR ACLEDA បង់ប្រាក់រួច សូមផ្ញើរូបភាពវិក្កយបត្រចូលឆាតនេះភ្លាមៗ!"
        )

    elif data.startswith("select_"):
        plan_key = data.split("_")[1]
        plan = PLANS[plan_key]
        pending_plan[query.from_user.id] = plan_key

        if not QR_FILE_ID:
            await query.message.reply_text("⚠️ Admin មិនទាន់ដាក់រូបភាព QR នៅឡើយទេ!")
            return

        caption_msg = (
            f"🛒 **អ្នកបានជ្រើសរើស៖ {plan['name']}**\n"
            f"💵 **តម្លៃត្រូវទូទាត់៖ {plan['price']}**\n\n"
            f"✨ **អត្ថប្រយោជន៍ទទួលបាន៖**\n{plan['desc']}\n\n"
            "🏦 **សូមស្កេន QR ACLEDA ខាងលើដើម្បីបង់ប្រាក់**\n"
            "📩 បង់រួច សូម **ផ្ញើរូបភាពវិក្កយបត្រ (Screenshot)** ចូលក្នុងឆាតនេះផ្ទាល់!"
        )
        await query.message.reply_photo(photo=QR_FILE_ID, caption=caption_msg, parse_mode="Markdown")

    elif data.startswith("approve_"):
        if query.from_user.id == ADMIN_ID:
            parts = data.split("_")
            target_id = int(parts[1])
            plan_key = parts[2]
            user_tiers[target_id] = plan_key
            plan_name = PLANS[plan_key]["name"]

            await query.edit_message_caption(
                caption=f"✅ **បានអនុម័ត {plan_name} ឱ្យ ID:** `{target_id}`",
                parse_mode="Markdown",
            )
            await context.bot.send_message(
                chat_id=target_id,
                text=f"🎉 **អបអរសាទរ! គណនីរបស់អ្នកត្រូវបានដំឡើងទៅជា {plan_name} រួចរាល់ហើយ!**\nសូមសាកល្បងសួរសំណួរឥឡូវនេះ!",
                parse_mode="Markdown",
            )

    elif data.startswith("reject_"):
        if query.from_user.id == ADMIN_ID:
            target_id = int(data.split("_")[1])
            await query.edit_message_caption(
                caption=f"❌ **បានបដិសេធវិក្កយបត្ររបស់ ID:** `{target_id}`",
                parse_mode="Markdown",
            )
            await context.bot.send_message(
                chat_id=target_id,
                text="❌ **វិក្កយបត្ររបស់អ្នកមិនត្រឹមត្រូវទេ!** សូមពិនិត្យ និងផ្ញើរូបភាពវិក្កយបត្រម្តងទៀត ឬទាក់ទង Admin។",
                parse_mode="Markdown",
            )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
