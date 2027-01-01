import os
import asyncio
import threading
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import edge_tts
from flask import Flask

# Render Environment থেকে সরাসরি টোকেন নেওয়া হচ্ছে
BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# ইউজার কোন ভয়েস সিলেক্ট করেছে তা মনে রাখার জন্য
user_voices = {}

# বাংলা ভয়েস লিস্ট (বাংলাদেশ ও কলকাতা)
VOICES = {
    "bd_female": ("bn-BD-NabanitaNeural", "🇧🇩 মেয়ে কণ্ঠ (নবনীতা)"),
    "bd_male": ("bn-BD-PradeepNeural", "🇧🇩 ছেলে কণ্ঠ (প্রদীপ)"),
    "in_female": ("bn-IN-TanishaaNeural", "🇮🇳 মেয়ে কণ্ঠ (তানিশা)"),
    "in_male": ("bn-IN-BashkarNeural", "🇮🇳 ছেলে কণ্ঠ (ভাস্কর)")
}

# ভয়েস সিলেক্ট করার বাটন তৈরি
def get_voice_keyboard():
    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [
        InlineKeyboardButton(text=label, callback_data=key)
        for key, (_, label) in VOICES.items()
    ]
    markup.add(*buttons)
    return markup

# /start এবং /voice কমান্ড
@bot.message_handler(commands=['start', 'voice'])
def send_welcome(message):
    user_id = message.from_user.id
    if user_id not in user_voices:
        user_voices[user_id] = "bd_female"
        
    current_voice_label = VOICES[user_voices[user_id]][1]
    bot.send_message(
        message.chat.id,
        f"স্বাগতম! 🎙️\n\nবর্তমানে সিলেক্ট করা ভয়েস: **{current_voice_label}**\n\nনিচের বাটন থেকে পছন্দের কণ্ঠ বেছে নাও এবং তারপর যেকোনো বাংলা লেখা পাঠাও:",
        reply_markup=get_voice_keyboard(),
        parse_mode="Markdown"
    )

# বাটন ক্লিক হ্যান্ডলার
@bot.callback_query_handler(func=lambda call: call.data in VOICES)
def callback_voice(call):
    user_id = call.from_user.id
    user_voices[user_id] = call.data
    selected_label = VOICES[call.data][1]
    
    bot.answer_callback_query(call.id, f"সিলেক্ট হয়েছে: {selected_label}")
    bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=f"✅ ভয়েস পরিবর্তন করা হয়েছে!\n\nবর্তমান কণ্ঠ: **{selected_label}**\nএখন তোমার টেক্সট (Prompt) লিখে পাঠাও 👇",
        reply_markup=get_voice_keyboard(),
        parse_mode="Markdown"
    )

# অডিও জেনারেট করার ফাংশন
async def generate_audio(text, voice, output_file):
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_file)

# ইউজারের টেক্সট মেসেজ রিসিভ করে অডিও পাঠানো
@bot.message_handler(func=lambda message: True)
def handle_text(message):
    user_id = message.from_user.id
    text = message.text
    
    if not text:
        return

    voice_key = user_voices.get(user_id, "bd_female")
    voice_id, voice_label = VOICES[voice_key]
    
    wait_msg = bot.reply_to(message, "⏳ অডিও তৈরি হচ্ছে, একটু অপেক্ষা করো...")
    file_name = f"voice_{user_id}_{message.message_id}.mp3"

    try:
        asyncio.run(generate_audio(text, voice_id, file_name))
        
        with open(file_name, 'rb') as audio:
            bot.send_audio(
                message.chat.id, 
                audio, 
                caption=f"🎙️ ভয়েস: {voice_label}",
                reply_to_message_id=message.message_id
            )
        bot.delete_message(message.chat.id, wait_msg.message_id)
        
    except Exception as e:
        bot.edit_message_text(f"❌ দুঃখিত, অডিও তৈরি করতে সমস্যা হয়েছে:\n{e}", message.chat.id, wait_msg.message_id)
        
    finally:
        if os.path.exists(file_name):
            os.remove(file_name)

# Render-এর জন্য ওয়েব সার্ভার
@app.route('/')
def home():
    return "Bangla TTS Bot is Running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    print("Bot is running...")
    bot.infinity_polling()
