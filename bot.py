import os
import html
import threading
import requests
from flask import Flask
import telebot

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_REPO = os.environ.get("GITHUB_REPO")

bot = telebot.TeleBot(TELEGRAM_TOKEN)
app = Flask(__name__)

@app.route('/')
def home():
    return "Leo Sir's Kids Cartoon Studio Bot Controller is Alive 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def trigger_github_worker(chat_id: str, user_prompt: str):
    base_api = "https://" + "api." + "github.com" + "/repos/"
    url = f"{base_api}{GITHUB_REPO}/actions/workflows/make_cartoon.yml/dispatches"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    payload = {
        "ref": "main",
        "inputs": {
            "chat_id": str(chat_id),
            "prompt": user_prompt
        }
    }
    res = requests.post(url, json=payload, headers=headers, timeout=15)
    return res.status_code == 204, res.text

@bot.message_handler(commands=['start', 'help'])
def welcome(message):
    bot.reply_to(
        message,
        "🎬 <b>YouTube Kids AI Cartoon Studio Bot রেডি!</b>\n\n"
        "শুধু তোমার কার্টুনের আইডিয়া বা কয়েক লাইন প্রম্পট লিখে পাঠাও।\n"
        "বট নিজে থেকেই ১২-১৫ মিনিটের কার্টুন ভিডিও, ইংরেজি ভয়েস, SRT, ভাইরাল থাম্বনেইল এবং Title, Description ও Tags বানিয়ে এখানে পাঠিয়ে দেবে!",
        parse_mode="HTML"
    )

@bot.message_handler(func=lambda m: True, content_types=['text'])
def handle_prompt(message):
    idea = message.text.strip()
    if len(idea) < 4:
        bot.reply_to(message, "⚠️ দয়া করে কার্টুনের আইডিয়াটি আরেকটু বিস্তারিত লিখো।")
        return

    ok, err = trigger_github_worker(message.chat.id, idea)
    if ok:
        bot.reply_to(
            message,
            f"🚀 <b>অর্ডার রিসিভ হয়েছে!</b>\n\n"
            f"🎬 <b>আইডিয়া:</b> <i>{html.escape(idea)}</i>\n"
            f"⚙️ <b>স্ট্যাটাস:</b> GitHub ক্লাউড সুপার-সার্ভারে তোমার ১২-১৫ মিনিটের (৮০+ সিন) কার্টুন ভিডিও তৈরির কাজ শুরু হয়ে গেছে!\n"
            f"⏳ <i>(রেন্ডারিং শেষ হলেই ভিডিও, অডিও, থাম্বনেইল ও SEO প্যাক অটোমেটিক এখানে চলে আসবে)</i>",
            parse_mode="HTML"
        )
    else:
        bot.reply_to(message, f"❌ GitHub সার্ভার চালু করতে সমস্যা হয়েছে:\n<code>{html.escape(err)}</code>", parse_mode="HTML")

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    print("Cartoon Controller Bot is running...")
    bot.infinity_polling()

