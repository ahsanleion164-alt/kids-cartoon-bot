import os
import time
import html
import asyncio
import random
import requests
from PIL import Image, ImageDraw, ImageFont
import telebot
import edge_tts
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

try:
    from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
except ImportError:
    from moviepy import ImageClip, AudioFileClip, concatenate_videoclips

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
CHAT_ID = os.environ.get("CHAT_ID")
USER_PROMPT = os.environ.get("USER_PROMPT")

bot = telebot.TeleBot(TELEGRAM_TOKEN)
client = genai.Client(api_key=GEMINI_API_KEY)

WORK_DIR = "workspace"
os.makedirs(WORK_DIR, exist_ok=True)

class SceneItem(BaseModel):
    scene_number: int
    narration_text: str = Field(description="Engaging kids story narration for this scene (15-22 words).")
    image_prompt: str = Field(description="3D Pixar/Disney style kids cartoon prompt keeping main characters identical in appearance and clothing.")

class CartoonBlueprint(BaseModel):
    viral_title: str = Field(description="High-CTR YouTube Kids viral title.")
    youtube_description: str = Field(description="SEO optimized YouTube description with story summary and hashtags.")
    youtube_tags: str = Field(description="Comma-separated VidIQ-style high-search YouTube Kids tags.")
    thumbnail_prompt: str = Field(description="Vibrant 3D cartoon thumbnail image prompt: main character with shocked/surprised expression, glowing bright colors, NO text inside image.")
    thumbnail_big_text: str = Field(description="Strictly 3 to 4 words in ALL CAPS for giant thumbnail text.")
    scenes: list[SceneItem] = Field(description="List of 80 to 85 sequential scenes for a 12-15 minute story. First 3 scenes must be a strong 30-second hook.")

def generate_blueprint(idea: str) -> CartoonBlueprint:
    prompt = f"""
    You are an expert YouTube Kids viral content strategist (VidIQ + Pixar Storyteller).
    User Idea: "{idea}"

    Create a 12 to 15-minute kids animated story blueprint:
    1. Research the best viral angle for kids audiences.
    2. First 3 scenes MUST form an exciting, funny, or mysterious 30-second hook so viewers never scroll away.
    3. Break the story into 80 to 85 sequential scenes (total ~1,600-1,850 words so spoken audio is 12-15 minutes).
    4. Keep main character appearance, colors, and style 100% consistent in every 'image_prompt'.
    5. Provide VidIQ-style Title, Description, Tags, and Thumbnail details (3-4 words giant text + shocked expression character).
    """
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=CartoonBlueprint,
            temperature=0.7
        )
    )
    return CartoonBlueprint.model_validate_json(response.text)

async def _build_audio_srt(full_text: str, audio_path: str, srt_path: str):
    communicate = edge_tts.Communicate(full_text, voice="en-US-AnaNeural", rate="-5%")
    submaker = edge_tts.SubMaker()
    with open(audio_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                if hasattr(submaker, "feed"):
                    submaker.feed(chunk)
                else:
                    submaker.create_sub((chunk["offset"], chunk["duration"]), chunk["text"])
    with open(srt_path, "w", encoding="utf-8") as sf:
        if hasattr(submaker, "get_srt"):
            sf.write(submaker.get_srt())
        else:
            sf.write(submaker.generate_subs())

def download_image(prompt: str, path: str):
    encoded = requests.utils.quote(f"{prompt}, 3d pixar animation style, vibrant bright colors, 4k, high detail")
    seed = random.randint(1, 999999)
    img_base = "https://" + "image." + "pollinations.ai" + "/prompt/"
    url = f"{img_base}{encoded}?width=1280&height=720&seed={seed}&nologo=true"
    for _ in range(3):
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(path, "wb") as f:
                    f.write(r.content)
                return
        except Exception:
            time.sleep(2)
    Image.new("RGB", (1280, 720), color=(40, 150, 250)).save(path)

def make_thumbnail(thumb_prompt: str, big_text: str, out_path: str):
    raw = os.path.join(WORK_DIR, "raw_thumb.jpg")
    download_image(thumb_prompt, raw)
    img = Image.open(raw).convert("RGB")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 90)
    except Exception:
        font = ImageFont.load_default()
    text = big_text.upper()
    x, y = 55, 530
    for dx in range(-5, 6):
        for dy in range(-5, 6):
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0))
    draw.text((x, y), text, font=font, fill=(255, 235, 0))
    img.save(out_path, quality=95)

def upload_large_file(file_path: str):
    upload_api = "https://" + "litterbox." + "catbox.moe" + "/resources/internals/api.php"
    try:
        with open(file_path, "rb") as f:
            res = requests.post(
                upload_api,
                data={"reqtype": "fileupload", "time": "72h"},
                files={"fileToUpload": f},
                timeout=120
            )
            if res.status_code == 200 and res.text.startswith("http"):
                return res.text.strip()
    except Exception:
        pass
    return None

def main():
    try:
        bot.send_message(CHAT_ID, "🧠 <b>ধাপ ১/৪:</b> স্ক্রিপ্ট ও ৮০+ দৃশ্যের প্রম্পট তৈরি হচ্ছে...", parse_mode="HTML")
        bp = generate_blueprint(USER_PROMPT)

        audio_path = os.path.join(WORK_DIR, "voiceover.mp3")
        srt_path = os.path.join(WORK_DIR, "subtitles.srt")
        full_text = " ".join([s.narration_text.strip() for s in bp.scenes])
        asyncio.run(_build_audio_srt(full_text, audio_path, srt_path))

        bot.send_message(CHAT_ID, f"🎨 <b>ধাপ ২/৪:</b> ইংরেজি ভয়েস রেডি! এখন {len(bp.scenes)}টি দৃশ্যের ছবি তৈরি হচ্ছে...", parse_mode="HTML")
        img_paths = []
        for i, sc in enumerate(bp.scenes):
            p = os.path.join(WORK_DIR, f"scene_{i+1:03d}.jpg")
            download_image(sc.image_prompt, p)
            img_paths.append(p)

        thumb_path = os.path.join(WORK_DIR, "thumbnail.jpg")
        make_thumbnail(bp.thumbnail_prompt, bp.thumbnail_big_text, thumb_path)

        bot.send_message(CHAT_ID, "🎬 <b>ধাপ ৩/৪:</b> সব ক্লিপ অ্যানিমেট করে ১২-১৫ মিনিটের ভিডিও রেন্ডার হচ্ছে...", parse_mode="HTML")
        audio_clip = AudioFileClip(audio_path)
        dur_per_clip = audio_clip.duration / len(img_paths)

        clips = []
        for idx, p in enumerate(img_paths):
            raw_clip = ImageClip(p)
            c = raw_clip.with_duration(dur_per_clip) if hasattr(raw_clip, "with_duration") else raw_clip.set_duration(dur_per_clip)
            if hasattr(c, "resized"):
                c = c.resized(lambda t: 1.0 + 0.07 * (t / dur_per_clip)) if idx % 2 == 0 else c.resized(lambda t: 1.07 - 0.07 * (t / dur_per_clip))
            else:
                c = c.resize(lambda t: 1.0 + 0.07 * (t / dur_per_clip)) if idx % 2 == 0 else c.resize(lambda t: 1.07 - 0.07 * (t / dur_per_clip))
            clips.append(c)

        video_silent = concatenate_videoclips(clips, method="compose")
        final_mp4 = os.path.join(WORK_DIR, "final_cartoon_with_voice.mp4")
        silent_mp4 = os.path.join(WORK_DIR, "cartoon_video_only.mp4")

        merged = False
        try:
            final_vid = video_silent.with_audio(audio_clip) if hasattr(video_silent, "with_audio") else video_silent.set_audio(audio_clip)
            final_vid.write_videofile(final_mp4, fps=24, codec="libx264", audio_codec="aac", preset="ultrafast", threads=4, logger=None)
            merged = True
        except Exception:
            video_silent.write_videofile(silent_mp4, fps=24, codec="libx264", preset="ultrafast", threads=4, logger=None)

        bot.send_message(CHAT_ID, "✅ <b>ধাপ ৪/৪:</b> সব রেডি! ফাইলগুলো পাঠানো হচ্ছে...", parse_mode="HTML")

        if merged:
            size_mb = os.path.getsize(final_mp4) / (1024 * 1024)
            if size_mb <= 48:
                with open(final_mp4, "rb") as vf:
                    bot.send_video(CHAT_ID, vf, caption="🎬 <b>তোমার সম্পূর্ণ ১২-১৫ মিনিটের কার্টুন ভিডিও (ভয়েসসহ)!</b>", parse_mode="HTML")
            else:
                dl_link = upload_large_file(final_mp4)
                bot.send_message(
                    CHAT_ID,
                    f"🎬 <b>তোমার সম্পূর্ণ ১২-১৫ মিনিটের কার্টুন ভিডিও (ভয়েসসহ) রেডি!</b>\n"
                    f"📦 সাইজ: <code>{size_mb:.1f} MB</code> (টেলিগ্রামের ৫০ MB লিমিটের চেয়ে বড় হওয়ায় সরাসরি ডাউনলোড লিংক দেওয়া হলো):\n\n"
                    f"📥 <b>Download Link:</b> {dl_link}",
                    parse_mode="HTML"
                )
        else:
            dl_link = upload_large_file(silent_mp4)
            bot.send_message(CHAT_ID, f"⚠️ ভিডিও এবং অডিও আলাদাভাবে দেওয়া হলো:\n🎥 <b>Video Link:</b> {dl_link}", parse_mode="HTML")

        with open(audio_path, "rb") as af:
            bot.send_audio(CHAT_ID, af, caption="🎙️ <b>English Voiceover (MP3)</b>", parse_mode="HTML")
        with open(srt_path, "rb") as sf:
            bot.send_document(CHAT_ID, sf, caption="📝 <b>Subtitles (SRT)</b>", parse_mode="HTML")
        with open(thumb_path, "rb") as tf:
            bot.send_photo(CHAT_ID, tf, caption="🖼️ <b>Viral YouTube Kids Thumbnail</b>", parse_mode="HTML")

        seo_msg = (
            f"🚀 <b>VIRAL YOUTUBE SEO PACK</b>\n\n"
            f"📌 <b>Title:</b>\n<code>{html.escape(bp.viral_title)}</code>\n\n"
            f"📝 <b>Description:</b>\n{html.escape(bp.youtube_description)}\n\n"
            f"🏷️ <b>Tags:</b>\n<code>{html.escape(bp.youtube_tags)}</code>"
        )
        bot.send_message(CHAT_ID, seo_msg, parse_mode="HTML")

    except Exception as e:
        bot.send_message(CHAT_ID, f"❌ ভিডিও তৈরিতে এরর হয়েছে:\n<code>{html.escape(str(e))}</code>", parse_mode="HTML")

if __name__ == "__main__":
    main()

