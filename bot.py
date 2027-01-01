import os
import asyncio
import threading
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import edge_tts
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# ইউজারের সেটিংস মনে রাখার জন্য (ডিফল্ট হিসেবে তোমার দেওয়া ভয়েসের সেটিংস রাখা হলো)
user_settings = {}

# বাংলা ভয়েস লিস্ট
VOICES = {
    "bd_male": ("bn-BD-PradeepNeural", "🇧🇩 ছেলে (প্রদীপ)"),
    "bd_female": ("bn-BD-NabanitaNeural", "🇧🇩 মেয়ে (নবনীতা)"),
    "in_male": ("bn-IN-BashkarNeural", "🇮🇳 ছেলে (ভাস্কর)"),
    "in_female": ("bn-IN-TanishaaNeural", "🇮🇳 মেয়ে (তানিশা)")
}

# স্পিড (গতি) অপশন
SPEEDS = {
    "story": ("-12%", "🎯 গল্প/মোটিভেশনাল (-12%)"),
    "slow": ("-25%", "🐢 ধীর (-25%)"),
    "normal": ("+0%", "🚶 স্বাভাবিক (0%)"),
    "fast": ("+20%", "🐇 দ্রুত (+20%)")
}

# পিচ (গলার স্বর মোটা/চিকন) অপশন
PITCHES = {
    "story": ("-8Hz", "🎯 গভীর/শান্ত (-8Hz)"),
    "deep": ("-18Hz", "🔊 বেশি মোটা (-18Hz)"),
    "normal": ("+0Hz", "🎙️ স্বাভাবিক (0Hz)"),
    "high": ("+18Hz", "🔔 চিকন/মিষ্টি (+18Hz)")
}

# ডিফল্ট সেটিংস (তোমার দেওয়া অডিওর সাথে ম্যাচ করা)
def get_user_config(user_id):
    if user_id not in user_settings:
        user_settings[user_id] = {
            "voice": "bd_male",
            "speed": "story",
            "pitch": "story"
        }
    return user_settings[user_id]

# কন্ট্রোল প্যানেল বাটন তৈরি
def get_control_keyboard(user_id):
    config = get_user_config(user_id)
    markup = InlineKeyboardMarkup(row_width=2)
    
    # ১. কণ্ঠ বাটন
    voice_buttons = []
    for key, (_, label) in VOICES.items():
        text = f"✅ {label}" if config["voice"] == key else label
        voice_buttons.append(InlineKeyboardButton(text=text, callback_data=f"v_{key}"))
    markup.add(*voice_buttons)
    
    # ২. স্পিড বাটন
    speed_buttons = []
    for key, (_, label) in SPEEDS.items():
        text = f"✅ {label}" if config["speed"] == key else label
        speed_buttons.append(InlineKeyboardButton(text=text, callback_data=f"s_{key}"))
    markup.add(*speed_buttons)
    
    # ৩. পিচ বাটন
    pitch_buttons = []
    for key, (_, label) in PITCHES.items():
        text = f"✅ {label}" if config["pitch"] == key else label
        pitch_buttons.append(InlineKeyboardButton(text=text, callback_data=f"p_{key}"))
    markup.add(*pitch_buttons)
    
    return markup

# বর্তমান সেটিংস টেক্সট তৈরি
def get_status_text(user_id):
    config = get_user_config(user_id)
    v_label = VOICES[config["voice"]][1]
    s_label = SPEEDS[config["speed"]][1]
    p_label = PITCHES[config["pitch"]][1]
    
    return (
        f"🎛️ **ভয়েস কন্ট্রোল প্যানেল**\n\n"
        f"🗣️ **কণ্ঠ:** {v_label}\n"
        f"⚡ **স্পিড (গতি):** {s_label}\n"
        f"🎵 **পিচ (স্বর):** {p_label}\n\n"
        f"*(বর্তমানে আপনার দেওয়া অডিওর স্টাইল ডিফল্টভাবে সেট করা আছে)*\n"
        f"যেকোনো বাংলা লেখা পাঠান 👇"
    )

# /start এবং /settings কমান্ড
@bot.message_handler(commands=['start', 'settings', 'voice'])
def send_welcome(message):
    user_id = message.from_user.id
    bot.send_message(
        message.chat.id,
        get_status_text(user_id),
        reply_markup=get_control_keyboard(user_id),
        parse_mode="Markdown"
    )

# বাটন ক্লিক হ্যান্ডলার
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id
    config = get_user_config(user_id)
    data = call.data
    
    if data.startswith("v_"):
        config["voice"] = data[2:]
    elif data.startswith("s_"):
        config["speed"] = data[2:]
    elif data.startswith("p_"):
        config["pitch"] = data[2:]
        
    bot.answer_callback_query(call.id, "সেটিংস আপডেট হয়েছে!")
    try:
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=get_status_text(user_id),
            reply_markup=get_control_keyboard(user_id),
            parse_mode="Markdown"
        )
    except Exception:
        pass

# অডিও জেনারেট করার ফাংশন
async def generate_audio(text, voice, rate, pitch, output_file):
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await communicate.save(output_file)

# টেক্সট মেসেজ রিসিভ করে অডিও পাঠানো
@bot.message_handler(func=lambda message: True)
def handle_text(message):
    user_id = message.from_user.id
    text = message.text
    
    if not text:
        return

    config = get_user_config(user_id)
    voice_id, voice_label = VOICES[config["voice"]]
    rate_val, speed_label = SPEEDS[config["speed"]]
    pitch_val, pitch_label = PITCHES[config["pitch"]]
    
    wait_msg = bot.reply_to(message, "⏳ কাস্টম ভয়েস তৈরি হচ্ছে, একটু অপেক্ষা করো...")
    file_name = f"voice_{user_id}_{message.message_id}.mp3"

    try:
        asyncio.run(generate_audio(text, voice_id, rate_val, pitch_val, file_name))
        
        caption_text = f"🎙️ {voice_label} | {speed_label} | {pitch_label}"
        with open(file_name, 'rb') as audio:
            bot.send_audio(
                message.chat.id, 
                audio, 
                caption=caption_text,
                reply_to_message_id=message.message_id
            )
        bot.delete_message(message.chat.id, wait_msg.message_id)
        
    except Exception as e:
        bot.edit_message_text(f"❌ সমস্যা হয়েছে:\n{e}", message.chat.id, wait_msg.message_id)
        
    finally:
        if os.path.exists(file_name):
            os.remove(file_name)

# Render-এর জন্য ওয়েব সার্ভার
@app.route('/')
def home():
    return "Bangla Custom TTS Bot is Running!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

if __name__ == "__main__":
    threading.Thread(target=run_web).start()
    print("Bot is running...")
    bot.infinity_polling()
