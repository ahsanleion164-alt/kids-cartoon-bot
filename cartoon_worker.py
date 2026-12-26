import os
import time
import html
import asyncio
import random
import shutil
from concurrent.futures import ThreadPoolExecutor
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
    narration_text: str = Field(description="Expressive, dramatic kids story narration with natural pauses, exclamations, and warm storytelling tone (18-25 words).")
    image_prompt: str = Field(description="3D Pixar/Disney movie still prompt keeping main characters identical in appearance, face, and clothing.")

class CartoonBlueprint(BaseModel):
    viral_title: str = Field(description="High-CTR YouTube Kids viral title.")
    youtube_description: str = Field(description="SEO optimized YouTube description with story summary and hashtags.")
    youtube_tags: str = Field(description="Comma-separated VidIQ-style high-search YouTube Kids tags.")
    thumbnail_prompt: str = Field(description="Vibrant 3D Pixar movie poster scene: main character close-up with shocked/amazed expression, glowing magical lighting, NO text.")
    thumbnail_big_text: str = Field(description="Strictly 2 to 3 short punchy words in ALL CAPS (max 16 characters total) for thumbnail.")
    scenes: list[SceneItem] = Field(description="List of 55 to 60 sequential scenes for a 10-12 minute story. First 3 scenes must be a strong 30-second hook.")

def generate_blueprint(idea: str) -> CartoonBlueprint:
    prompt = f"""
    You are an expert YouTube Kids viral content strategist (VidIQ + Pixar Storyteller).
    User Idea: "{idea}"

    Create a 10 to 12-minute kids animated story blueprint:
    1. Research the best viral angle based on the real classic story.
    2. First 3 scenes MUST form an exciting, dramatic 30-second hook.
    3. Break the story into 55 to 60 sequential scenes (total ~1,400-1,550 words) with expressive storytelling punctuation (!, ?, ...) so voiceover sounds lively and emotional.
    4. Keep main character appearance, colors, and style 100% consistent in every 'image_prompt'.
    5. Provide VidIQ-style Title, Description, Tags, and Thumbnail details (max 2-3 short words giant text + close-up shocked character).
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

async def _build_audio_srt(scenes: list[SceneItem], audio_path: str, srt_path: str):
    styled_parts = []
    for s in scenes:
        line = s.narration_text.strip()
        if not line.endswith((".", "!", "?")):
            line += "."
        styled_parts.append(line + " ...")
    full_text = "  ".join(styled_parts)

    communicate = edge_tts.Communicate(full_text, voice="en-US-AriaNeural", rate="-3%", pitch="+4Hz")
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

def download_single_image(args):
    idx, prompt, path = args
    time.sleep((idx % 3) * 1.2)
    encoded = requests.utils.quote(f"{prompt}, 3d pixar animation movie still, vibrant lighting, 4k, ultra detailed")
    img_base = "https://" + "image." + "pollinations.ai" + "/prompt/"
    models = ["flux", "turbo"]

    for attempt in range(4):
        seed = random.randint(1, 999999)
        model = models[attempt % len(models)]
        url = f"{img_base}{encoded}?width=1280&height=720&seed={seed}&model={model}&nologo=true"
        try:
            r = requests.get(url, timeout=35)
            ctype = r.headers.get("Content-Type", "")
            if r.status_code == 200 and "image" in ctype and len(r.content) > 15000:
                with open(path, "wb") as f:
                    f.write(r.content)
                return True
        except Exception:
            pass
        time.sleep(2 + attempt)
    return False

def make_thumbnail(thumb_prompt: str, big_text: str, out_path: str, backup_scene: str = None):
    raw = os.path.join(WORK_DIR, "raw_thumb.jpg")
    ok = download_single_image((0, thumb_prompt, raw))
    if not ok:
        if backup_scene and os.path.exists(backup_scene):
            shutil.copy(backup_scene, raw)
        else:
            Image.new("RGB", (1280, 720), color=(25, 35, 65)).save(raw)

    img = Image.open(raw).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for y in range(420, 720):
        alpha = int(((y - 420) / 300) * 195)
        odraw.rectangle([(0, y), (1280, y + 1)], fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    text = " ".join(big_text.upper().split()[:3])

    font_size = 115
    font = None
    while font_size >= 55:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()
            break
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= 1140:
            break
        font_size -= 6

    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    x = max(40, (1280 - text_w) // 2)
    y = 555

    for dx in range(-7, 8):
        for dy in range(-7, 8):
            draw.text((x + dx, y + dy), text, font=font, fill=(10, 10, 10))
    draw.text((x, y), text, font=font, fill=(255, 225, 0))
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
        bot.send_message(CHAT_ID, "🧠 <b>ধাপ ১/৪:</b> স্ক্রিপ্ট ও দৃশ্যের প্রম্পট তৈরি হচ্ছে...", parse_mode="HTML")
        bp = generate_blueprint(USER_PROMPT)

        audio_path = os.path.join(WORK_DIR, "voiceover.mp3")
        srt_path = os.path.join(WORK_DIR, "subtitles.srt")
        asyncio.run(_build_audio_srt(bp.scenes, audio_path, srt_path))

        bot.send_message(CHAT_ID, f"⚡ <b>ধাপ ২/৪:</b> এক্সপ্রেসিভ ভয়েস রেডি! এখন একসাথে {len(bp.scenes)}টি 3D ছবি সুপার-ফাস্ট তৈরি হচ্ছে...", parse_mode="HTML")
        tasks = []
        img_paths = []
        for i, sc in enumerate(bp.scenes):
            p = os.path.join(WORK_DIR, f"scene_{i+1:03d}.jpg")
            img_paths.append(p)
            tasks.append((i, sc.image_prompt, p))

        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(download_single_image, tasks))

        last_good = next((p for p, ok in zip(img_paths, results) if ok and os.path.exists(p)), None)
        for p, ok in zip(img_paths, results):
            if ok and os.path.exists(p) and os.path.getsize(p) > 15000:
                last_good = p
            elif last_good:
                shutil.copy(last_good, p)
            else:
                Image.new("RGB", (1280, 720), color=(25, 35, 65)).save(p)

        thumb_path = os.path.join(WORK_DIR, "thumbnail.jpg")
        make_thumbnail(bp.thumbnail_prompt, bp.thumbnail_big_text, thumb_path, backup_scene=last_good)

        bot.send_message(CHAT_ID, "🚀 <b>ধাপ ৩/৪:</b> সুপার-ফাস্ট মোডে ভিডিও রেন্ডার হচ্ছে (মাত্র ১-২ মিনিট)...", parse_mode="HTML")
        audio_clip = AudioFileClip(audio_path)
        dur_per_clip = audio_clip.duration / len(img_paths)

        clips = []
        for p in img_paths:
            raw_clip = ImageClip(p)
            c = raw_clip.with_duration(dur_per_clip) if hasattr(raw_clip, "with_duration") else raw_clip.set_duration(dur_per_clip)
            clips.append(c)

        video_silent = concatenate_videoclips(clips, method="chain")
        final_mp4 = os.path.join(WORK_DIR, "final_cartoon_with_voice.mp4")
        silent_mp4 = os.path.join(WORK_DIR, "cartoon_video_only.mp4")

        merged = False
        try:
            final_vid = video_silent.with_audio(audio_clip) if hasattr(video_silent, "with_audio") else video_silent.set_audio(audio_clip)
            final_vid.write_videofile(final_mp4, fps=12, codec="libx264", audio_codec="aac", preset="ultrafast", threads=4, logger=None)
            merged = True
        except Exception:
            video_silent.write_videofile(silent_mp4, fps=12, codec="libx264", preset="ultrafast", threads=4, logger=None)

        bot.send_message(CHAT_ID, "✅ <b>ধাপ ৪/৪:</b> সব রেডি! ফাইলগুলো পাঠানো হচ্ছে...", parse_mode="HTML")

        if merged:
            size_mb = os.path.getsize(final_mp4) / (1024 * 1024)
            if size_mb <= 48:
                with open(final_mp4, "rb") as vf:
                    bot.send_video(CHAT_ID, vf, caption="🎬 <b>তোমার সম্পূর্ণ কার্টুন ভিডিও (ভয়েসসহ)!</b>", parse_mode="HTML")
            else:
                dl_link = upload_large_file(final_mp4)
                bot.send_message(
                    CHAT_ID,
                    f"🎬 <b>তোমার সম্পূর্ণ কার্টুন ভিডিও (ভয়েসসহ) রেডি!</b>\n"
                    f"📦 সাইজ: <code>{size_mb:.1f} MB</code>\n\n"
                    f"📥 <b>Download Link:</b> {dl_link}",
                    parse_mode="HTML"
                )
        else:
            dl_link = upload_large_file(silent_mp4)
            bot.send_message(CHAT_ID, f"⚠️ ভিডিও এবং অডিও আলাদাভাবে দেওয়া হলো:\n🎥 <b>Video Link:</b> {dl_link}", parse_mode="HTML")

        with open(audio_path, "rb") as af:
            bot.send_audio(CHAT_ID, af, caption="🎙️ <b>Expressive English Voiceover (MP3)</b>", parse_mode="HTML")
        with open(srt_path, "rb") as sf:
            bot.send_document(CHAT_ID, sf, caption="📝 <b>Subtitles (SRT)</b>", parse_mode="HTML")
        with open(thumb_path, "rb") as tf:
            bot.send_photo(CHAT_ID, tf, caption="🖼️ <b>Pro YouTube Kids Thumbnail</b>", parse_mode="HTML")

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


