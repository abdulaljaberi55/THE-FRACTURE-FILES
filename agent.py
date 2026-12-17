import os
import json
import time
import asyncio
import random
import urllib.parse
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if not hasattr(Image, 'ANTIALIAS'):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

import feedparser
import requests
import edge_tts
from google import genai
from moviepy.editor import (
    ImageClip, AudioFileClip, CompositeAudioClip,
    concatenate_videoclips
)
from moviepy.audio.AudioClip import AudioArrayClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# 1. إعدادات المفاتيح والملفات
GEMINI_API_KEY = os.environ.get("UAE_NEWS_AGEN")
YOUTUBE_TOKEN_JSON = os.environ.get("YOUTUBE_TOKEN_JSON")
BIBLE_FILE = "story_bible.json"
TEMP_DIR = "temp_media"
os.makedirs(TEMP_DIR, exist_ok=True)

client = genai.Client(api_key=GEMINI_API_KEY)

# 2. جلب أخبار الكوارث خلال آخر 24 ساعة
def fetch_recent_disaster():
    queries = [
        "factory explosion OR chemical spill OR industrial fire",
        "major earthquake OR tsunami OR volcanic eruption",
        "ship sinking OR port explosion OR power grid outage"
    ]
    random.shuffle(queries)
    base_news_url = "".join(["https://", "https://google.com", "/rss/search?q="])

    for q in queries:
        encoded_q = urllib.parse.quote(f"{q} when:1d")
        rss_url = f"{base_news_url}{encoded_q}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        if feed.entries:
            entry = feed.entries[0]
            return {
                "title": entry.title,
                "summary": entry.get("summary", entry.title),
                "link": entry.link
            }
    return {
        "title": "Unexplained Global Electromagnetic Anomaly Detected Across Monitoring Stations",
        "summary": "Sensors worldwide recorded sudden spikes in atmospheric pressure and minor grid fluctuations over the past 24 hours.",
        "link": "Classified Archive"
    }

# دالة مساعدة لاستدعاء Gemini مع 8 محاولات لتجاوز ضغط 503
def call_gemini_json(prompt):
    models_to_try = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    for attempt in range(8):
        model_name = models_to_try[attempt % len(models_to_try)]
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception:
            wait_sec = 15 + (attempt * 5)
            print(f"Gemini ({model_name}) attempt {attempt+1}/8 busy, retrying in {wait_sec}s...")
            time.sleep(wait_sec)
    raise RuntimeError("Gemini models temporarily unavailable after 8 attempts.")

# 3. توليد السيناريو في طلبين فقط (44 مشهداً = +3.5 دقائق)
def generate_full_episode(news, bible):
    ep_num = bible["episode_count"] + 1
    
    print("Writing Part 1/2 (Metadata + First 22 Scenes)...")
    part1_prompt = f"""
    You are the showrunner for "{bible['series_title']}".
    SYNDICATES: {json.dumps(bible['syndicates'])}
    WAR STATUS: {json.dumps(bible['war_status'])}
    RECENT SUMMARY: {bible['recent_episodes_summary'][-5:]}
    TODAY'S REAL NEWS: {news['title']} - {news['summary']}
    
    Write PART 1 (Acts 1 & 2) of Episode #{ep_num}, connecting today's real disaster to the shadow war between the 5 syndicates.
    Generate EXACTLY 22 scenes for Part 1. Each scene MUST have:
    - "narration": 18 to 24 words of dramatic English narration by The Archivist.
    - "image_prompt": Detailed anime visual prompt (no text in image), incorporating: "{bible['visual_style']}".
    
    OUTPUT STRICTLY JSON:
    {{
      "youtube_title": "Episode {ep_num}: ...",
      "youtube_description": "Disclaimer: Fictional sci-fi conspiracy drama inspired by global news.\\n\\n...",
      "episode_summary": "1-sentence summary of this episode",
      "updated_war_status": {json.dumps(bible['war_status'])},
      "scenes": [
        {{"narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    meta = call_gemini_json(part1_prompt)
    part1_scenes = meta.get("scenes", [])
    time.sleep(5)

    print("Writing Part 2/2 (Next 22 Scenes + Climax)...")
    last_narration = part1_scenes[-1]["narration"] if part1_scenes else news["title"]
    part2_prompt = f"""
    Continue Episode #{ep_num} of "{bible['series_title']}" right after this scene: "{last_narration}".
    Write PART 2 (Acts 3 & 4: Rival Syndicate Sabotage & Cliffhanger).
    Generate EXACTLY 22 scenes for Part 2. Each scene MUST have:
    - "narration": 18 to 24 words of dramatic English narration by The Archivist.
    - "image_prompt": Detailed anime visual prompt (no text in image), incorporating: "{bible['visual_style']}".
    
    OUTPUT STRICTLY JSON:
    {{
      "scenes": [
        {{"narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    part2_data = call_gemini_json(part2_prompt)
    meta["scenes"] = part1_scenes + part2_data.get("scenes", [])
    return meta

# 4. توليد الصوت عبر Edge-TTS مع إعادة المحاولة عند انقطاع الاتصال
async def generate_voice(text, output_path):
    voices = ["en-US-ChristopherNeural", "en-US-GuyNeural"]
    for attempt in range(5):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text, voice, rate="-4%", max_retries=3, retry_delay=2.0)
            await communicate.save(output_path)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                return True
        except Exception as e:
            print(f"TTS attempt {attempt+1}/5 interrupted ({e}), retrying...")
            await asyncio.sleep(2 * (attempt + 1))
    return False

# 5. توليد صور الأنمي
def generate_anime_image(prompt, output_path):
    encoded_prompt = urllib.parse.quote(prompt)
    seed = random.randint(1, 999999)
    base_img_url = "".join(["https://", "image.pollinations.ai", "/prompt/"])
    url = f"{base_img_url}{encoded_prompt}?width=1280&height=720&seed={seed}&nologo=true&model=flux"
    
    for attempt in range(3):
        try:
            res = requests.get(url, timeout=45)
            if res.status_code == 200 and len(res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(res.content)
                return True
        except Exception:
            time.sleep(4)
    return False
# 6. إضافة تأثير السينما والترجمة النصية على الصورة
def apply_cinematic_overlay(img_path, subtitle_text, out_path):
    img = Image.open(img_path).convert("RGBA").resize((1280, 720))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    draw.rectangle([(0, 0), (1280, 45)], fill=(0, 0, 0, 220))
    draw.rectangle([(0, 610), (1280, 720)], fill=(0, 0, 0, 210))
    
    words = subtitle_text.split()
    mid = len(words) // 2
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:])
    
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
        
    draw.text((640, 642), line1, fill=(240, 245, 255, 255), font=font, anchor="mm")
    draw.text((640, 678), line2, fill=(0, 220, 255, 255), font=font, anchor="mm")
    
    combined = Image.alpha_composite(img, overlay).convert("RGB")
    combined.save(out_path, quality=92)

# 7. توليد موسيقى خلفية غامضة برمجياً كمصفوفة NumPy صحيحة
def create_dark_ambient_audio(duration):
    sample_rate = 22050
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
    wave = (0.5 * np.sin(2 * np.pi * 55 * t) +
            0.3 * np.sin(2 * np.pi * 82.41 * t) +
            0.2 * np.sin(2 * np.pi * 110 * t))
    pulse = 0.7 + 0.3 * np.sin(2 * np.pi * 0.25 * t)
    val = (0.04 * wave * pulse).astype(np.float32)
    stereo = np.column_stack((val, val))
    return AudioArrayClip(stereo, fps=sample_rate).set_duration(duration)

# 8. المونتاج السينمائي المتنوع
def build_video(scenes):
    clips = []
    last_valid_img = None
    
    for idx, scene in enumerate(scenes):
        print(f"Rendering scene {idx+1}/{len(scenes)}...")
        audio_path = os.path.join(TEMP_DIR, f"audio_{idx}.mp3")
        raw_img_path = os.path.join(TEMP_DIR, f"raw_{idx}.jpg")
        final_img_path = os.path.join(TEMP_DIR, f"final_{idx}.jpg")
        
        voice_ok = asyncio.run(generate_voice(scene["narration"], audio_path))
        if not voice_ok:
            print(f"Skipping scene {idx+1} due to TTS failure.")
            continue
            
        success = generate_anime_image(scene["image_prompt"], raw_img_path)
        if success:
            last_valid_img = raw_img_path
        elif last_valid_img:
            raw_img_path = last_valid_img
        else:
            continue
            
        apply_cinematic_overlay(raw_img_path, scene["narration"], final_img_path)
        
        audio_clip = AudioFileClip(audio_path)
        dur = audio_clip.duration + 0.25
        
        motion_type = idx % 3
        base_clip = ImageClip(final_img_path).set_duration(dur)
        
        if motion_type == 0:
            video_clip = base_clip.resize(lambda t: 1.0 + 0.06 * (t / dur)).set_position("center")
        elif motion_type == 1:
            video_clip = base_clip.resize(lambda t: 1.06 - 0.06 * (t / dur)).set_position("center")
        else:
            video_clip = base_clip.resize(1.08).set_position(lambda t: (int(-40 * (t / dur)), "center"))
            
        video_clip = video_clip.set_audio(audio_clip).crossfadein(0.3)
        clips.append(video_clip)
        time.sleep(1.5)
        
    concatenated = concatenate_videoclips(clips, method="compose", padding=-0.3)
    total_dur = concatenated.duration
    bg_music = create_dark_ambient_audio(total_dur)
    final_audio = CompositeAudioClip([concatenated.audio, bg_music]).set_duration(total_dur)
    final_video = concatenated.set_audio(final_audio).set_duration(total_dur)
    
    output_video = "final_episode.mp4"
    final_video.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", threads=4)
    return output_video

# 9. الرفع التلقائي على يوتيوب
def upload_to_youtube(video_path, title, description):
    if not YOUTUBE_TOKEN_JSON:
        print("YouTube token missing.")
        return
    creds_data = json.loads(YOUTUBE_TOKEN_JSON)
    creds = Credentials.from_authorized_user_info(creds_data)
    youtube = build("youtube", "v3", credentials=creds)
    
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": ["anime", "conspiracy", "mystery", "sci-fi", "shadow war", "thriller"],
            "categoryId": "24"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True
        }
    }
    
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print(f"Uploaded successfully! Video ID: {response.get('id')}")

# التشغيل الرئيسي
if __name__ == "__main__":
    with open(BIBLE_FILE, "r", encoding="utf-8") as f:
        bible = json.load(f)
        
    news = fetch_recent_disaster()
    print("Selected News:", news["title"])
    
    script_data = generate_full_episode(news, bible)
    print(f"Total scenes generated: {len(script_data['scenes'])}")
    
    video_file = build_video(script_data["scenes"])
    upload_to_youtube(video_file, script_data["youtube_title"], script_data["youtube_description"])
    
    bible["episode_count"] += 1
    bible["war_status"] = script_data["updated_war_status"]
    bible["recent_episodes_summary"].append(f"Ep {bible['episode_count']}: {script_data['episode_summary']}")
    bible["recent_episodes_summary"] = bible["recent_episodes_summary"][-10:]
    
    with open(BIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(bible, f, indent=2)
