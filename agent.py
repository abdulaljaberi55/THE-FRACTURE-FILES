import os
import json
import time
import asyncio
import random
import urllib.parse
from datetime import datetime, timezone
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

# 2. جلب أخبار الكوارث الحقيقية وتاريخها خلال آخر 24 ساعة
def fetch_recent_disaster():
    queries = [
        "factory explosion OR chemical spill OR industrial fire",
        "major earthquake OR tsunami OR volcanic eruption",
        "ship sinking OR port explosion OR power grid outage"
    ]
    random.shuffle(queries)
    base_news_url = "".join(["https://", "https://google.com", "/rss/search?q="])
    today_str = datetime.now(timezone.utc).strftime("%B %d, %Y")

    for q in queries:
        encoded_q = urllib.parse.quote(f"{q} when:1d")
        rss_url = f"{base_news_url}{encoded_q}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        if feed.entries:
            entry = feed.entries[0]
            pub_date = entry.get("published", today_str)
            return {
                "title": entry.title,
                "date": pub_date,
                "summary": entry.get("summary", entry.title),
                "link": entry.link
            }
    return {
        "title": "Unexplained Global Electromagnetic Anomaly Detected Across Monitoring Stations",
        "date": today_str,
        "summary": "Sensors worldwide recorded sudden spikes in atmospheric pressure and minor grid fluctuations over the past 24 hours.",
        "link": "Classified Archive"
    }

# دالة مساعدة لاستدعاء Gemini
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
    raise RuntimeError("Gemini models temporarily unavailable.")

# 3. توليد السيناريو + تحليل ما حدث في الخفاء + بيانات الصورة المصغرة
def generate_full_episode(news, bible):
    ep_num = bible["episode_count"] + 1
    
    print("Writing Part 1/2 (Metadata, Shadow Analysis + First 14 Scenes)...")
    part1_prompt = f"""
    You are the showrunner for "{bible['series_title']}".
    SYNDICATES: {json.dumps(bible['syndicates'])}
    WAR STATUS: {json.dumps(bible['war_status'])}
    RECENT SUMMARY: {bible['recent_episodes_summary'][-5:]}
    TODAY'S REAL NEWS: {news['title']} (Date: {news['date']})
    
    Write PART 1 (The Incident & Clues) of Episode #{ep_num}, connecting today's real disaster to the shadow war between the 5 syndicates.
    Generate EXACTLY 14 scenes for Part 1. Each scene MUST have:
    - "speaker": Either "archivist" (main male narrator) or "analyst" (female intelligence officer reading intercepted data, use for 3-4 scenes).
    - "narration": 15 to 19 words of punchy, dramatic English narration.
    - "image_prompt": Concise, vivid anime scene description (maximum 25 words, NO text in image), dark sci-fi anime style, cinematic lighting.
    
    Also provide:
    - "thumbnail_hook": 3 to 4 uppercase words for the YouTube thumbnail (e.g. "NOT AN ACCIDENT", "SHADOW WAR ESCALATES").
    - "shadow_vision": A compelling 2-paragraph intelligence briefing explaining "What Happened in the Shadows" behind today's news event (which syndicate initiated it and who sabotaged it).
    
    OUTPUT STRICTLY JSON:
    {{
      "youtube_title": "Episode {ep_num}: ...",
      "thumbnail_hook": "...",
      "shadow_vision": "...",
      "episode_summary": "1-sentence summary of this episode",
      "updated_war_status": {json.dumps(bible['war_status'])},
      "scenes": [
        {{"speaker": "archivist", "narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    meta = call_gemini_json(part1_prompt)
    part1_scenes = meta.get("scenes", [])
    time.sleep(4)

    print("Writing Part 2/2 (Next 14 Scenes + Climax)...")
    last_narration = part1_scenes[-1]["narration"] if part1_scenes else news["title"]
    part2_prompt = f"""
    Continue Episode #{ep_num} of "{bible['series_title']}" right after: "{last_narration}".
    Write PART 2 (Rival Syndicate Sabotage & Cliffhanger).
    Generate EXACTLY 14 scenes for Part 2. Each scene MUST have:
    - "speaker": Either "archivist" or "analyst" (use "analyst" for 3-4 intercepted data scenes).
    - "narration": 15 to 19 words of punchy, dramatic English narration.
    - "image_prompt": Concise, vivid anime scene description (maximum 25 words, NO text in image), dark sci-fi anime style, cinematic lighting.
    
    OUTPUT STRICTLY JSON:
    {{
      "scenes": [
        {{"speaker": "archivist", "narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    part2_data = call_gemini_json(part2_prompt)
    meta["scenes"] = part1_scenes + part2_data.get("scenes", [])
    return meta
# 4. توليد الصوت المتنوع
async def generate_voice(text, output_path, speaker="archivist"):
    if speaker == "analyst":
        voices = ["en-US-AriaNeural", "en-US-JennyNeural"]
    else:
        voices = ["en-US-ChristopherNeural", "en-US-GuyNeural"]
        
    for attempt in range(5):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text, voice, rate="-4%", max_retries=3, retry_delay=2.0)
            await communicate.save(output_path)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                return True
        except Exception:
            await asyncio.sleep(2 * (attempt + 1))
    return False

# 5. توليد صور الأنمي من مصادر متعددة
def generate_anime_image(prompt, output_path, scene_idx):
    clean_prompt = f"dark sci-fi anime key visual, {prompt}, detailed background, moody lighting, high contrast, 4k"
    encoded_prompt = urllib.parse.quote(clean_prompt[:350])
    seed = random.randint(1, 9999999)
    
    base_pollinations = "".join(["https://", "image.pollinations.ai", "/prompt/"])
    base_airforce = "".join(["https://", "api.airforce", "/v1/imagine2?prompt="])
    
    endpoints = [
        f"{base_pollinations}{encoded_prompt}?width=1280&height=720&seed={seed}&nologo=true&model=turbo",
        f"{base_pollinations}{encoded_prompt}?width=1280&height=720&seed={seed+1}&nologo=true&model=flux",
        f"{base_airforce}{encoded_prompt}&model=flux"
    ]
    endpoints = endpoints[scene_idx % len(endpoints):] + endpoints[:scene_idx % len(endpoints)]
    headers = {"User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) Scene/{scene_idx}"}
    
    for url in endpoints:
        try:
            res = requests.get(url, headers=headers, timeout=40)
            if res.status_code == 200 and len(res.content) > 8000 and b"<!DOCTYPE html>" not in res.content[:100]:
                with open(output_path, "wb") as f:
                    f.write(res.content)
                return True
        except Exception:
            pass
        time.sleep(2)
    return False

# 6. تصميم الصورة المصغرة (Thumbnail) من أنظف لقطة في الحلقة لضمان عملها 100%
def create_custom_thumbnail(clean_source_img, hook_text, ep_num):
    final_thumb = "episode_thumbnail.jpg"
    if not clean_source_img or not os.path.exists(clean_source_img):
        print("No valid source image found for thumbnail.")
        return None
        
    img = Image.open(clean_source_img).convert("RGBA").resize((1280, 720))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    # تظليل سفلي وإطار متوهج
    draw.rectangle([(0, 490), (1280, 720)], fill=(5, 8, 15, 225))
    draw.rectangle([(0, 0), (1280, 720)], outline=(0, 220, 255, 240), width=10)
    
    # شارة حمراء علوية
    draw.rectangle([(35, 35), (450, 100)], fill=(215, 25, 45, 245))
    
    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 28)
        font_hook = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
    except Exception:
        font_badge = ImageFont.load_default()
        font_hook = ImageFont.load_default()
        
    draw.text((242, 67), f"FILE #{ep_num:03d} // CLASSIFIED", fill=(255, 255, 255, 255), font=font_badge, anchor="mm")
    
    clean_hook = hook_text.upper()[:26]
    draw.text((645, 608), clean_hook, fill=(0, 0, 0, 255), font=font_hook, anchor="mm")
    draw.text((640, 603), clean_hook, fill=(0, 235, 255, 255), font=font_hook, anchor="mm")
    
    combined = Image.alpha_composite(img, overlay).convert("RGB")
    combined.save(final_thumb, quality=95)
    print("Thumbnail file created locally:", final_thumb)
    return final_thumb

# 7. إضافة واجهة استخباراتية (Anime HUD) + ترجمة سينمائية
def apply_anime_hud_overlay(img_path, subtitle_text, speaker, scene_idx, total_scenes, ep_num, out_path):
    img = Image.open(img_path).convert("RGBA").resize((1280, 720))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    for y in range(45, 610, 4):
        draw.line([(0, y), (1280, y)], fill=(0, 20, 30, 35), width=1)
        
    draw.rectangle([(0, 0), (1280, 48)], fill=(5, 10, 18, 230))
    draw.rectangle([(0, 608), (1280, 720)], fill=(5, 10, 18, 225))
    
    accent = (255, 180, 0, 200) if speaker == "analyst" else (0, 220, 255, 180)
    draw.line([(20, 60), (70, 60)], fill=accent, width=2)
    draw.line([(20, 60), (20, 110)], fill=accent, width=2)
    draw.line([(1210, 60), (1260, 60)], fill=accent, width=2)
    draw.line([(1260, 60), (1260, 110)], fill=accent, width=2)
    
    try:
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 25)
        font_hud = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 16)
    except Exception:
        font_sub = ImageFont.load_default()
        font_hud = ImageFont.load_default()
        
    source_tag = "INTEL ANALYST // INTERCEPT" if speaker == "analyst" else "THE ARCHIVIST // MAIN FEED"
    hud_left = f"ARCHIVE // FILE #{ep_num:03d}  |  NODE {scene_idx+1:02d}/{total_scenes:02d}"
    draw.text((30, 24), hud_left, fill=(0, 220, 255, 230), font=font_hud, anchor="lm")
    draw.text((1250, 24), source_tag, fill=accent, font=font_hud, anchor="rm")
    
    for b in range(14):
        bar_h = random.randint(6, 26)
        bx = 40 + (b * 8)
        draw.rectangle([(bx, 595 - bar_h), (bx + 4, 595)], fill=accent)
    
    words = subtitle_text.split()
    mid = len(words) // 2
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:])
    
    sub_color = (255, 210, 90, 255) if speaker == "analyst" else (0, 225, 255, 255)
    draw.text((640, 642), line1, fill=(245, 248, 255, 255), font=font_sub, anchor="mm")
    draw.text((640, 678), line2, fill=sub_color, font=font_sub, anchor="mm")
    
    combined = Image.alpha_composite(img, overlay).convert("RGB")
    combined.save(out_path, quality=92)
# 8. توليد موسيقى خلفية غامضة برمجياً
def create_dark_ambient_audio(duration):
    sample_rate = 22050
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
    wave = (0.5 * np.sin(2 * np.pi * 55 * t) +
            0.3 * np.sin(2 * np.pi * 82.41 * t) +
            0.2 * np.sin(2 * np.pi * 110 * t))
    pulse = 0.7 + 0.3 * np.sin(2 * np.pi * 0.25 * t)
    val = (0.045 * wave * pulse).astype(np.float32)
    stereo = np.column_stack((val, val))
    return AudioArrayClip(stereo, fps=sample_rate).set_duration(duration)

def format_timestamp(seconds):
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"

# 9. المونتاج السينمائي + حفظ أفضل صورة خام للغلاف
def build_video(scenes, ep_num):
    clips = []
    valid_images_pool = []
    unique_count = 0
    current_time = 0.0
    chapters = ["00:00 The Incident & Cover Story"]
    
    for idx, scene in enumerate(scenes):
        print(f"Rendering scene {idx+1}/{len(scenes)}...")
        speaker = scene.get("speaker", "archivist")
        audio_path = os.path.join(TEMP_DIR, f"audio_{idx}.mp3")
        raw_img_path = os.path.join(TEMP_DIR, f"raw_{idx}.jpg")
        final_img_path = os.path.join(TEMP_DIR, f"final_{idx}.jpg")
        
        voice_ok = asyncio.run(generate_voice(scene["narration"], audio_path, speaker))
        if not voice_ok:
            continue
            
        success = generate_anime_image(scene["image_prompt"], raw_img_path, idx)
        if success:
            valid_images_pool.append(raw_img_path)
            unique_count += 1
        elif valid_images_pool:
            raw_img_path = valid_images_pool[idx % len(valid_images_pool)]
        else:
            continue
            
        if idx == 7:
            chapters.append(f"{format_timestamp(current_time)} Intercepted Intel & Clues")
        elif idx == 14:
            chapters.append(f"{format_timestamp(current_time)} Rival Syndicate Sabotage")
        elif idx == 22:
            chapters.append(f"{format_timestamp(current_time)} Shadow War Balance Update")
            
        apply_anime_hud_overlay(raw_img_path, scene["narration"], speaker, idx, len(scenes), ep_num, final_img_path)
        
        audio_clip = AudioFileClip(audio_path)
        dur = audio_clip.duration + 0.25
        current_time += max(0.1, dur - 0.35)
        
        motion_type = idx % 4
        base_clip = ImageClip(final_img_path).set_duration(dur)
        
        if motion_type == 0:
            video_clip = base_clip.resize(lambda t: 1.0 + 0.08 * (t / dur)).set_position("center")
        elif motion_type == 1:
            video_clip = base_clip.resize(lambda t: 1.08 - 0.08 * (t / dur)).set_position("center")
        elif motion_type == 2:
            video_clip = base_clip.resize(1.10).set_position(lambda t: (int(-50 * (t / dur)), "center"))
        else:
            video_clip = base_clip.resize(1.10).set_position(lambda t: (int(-50 + 50 * (t / dur)), "center"))
            
        video_clip = video_clip.set_audio(audio_clip).crossfadein(0.35)
        clips.append(video_clip)
        time.sleep(2.2)
        
    print(f"Total unique images generated: {unique_count}/{len(scenes)}")
    concatenated = concatenate_videoclips(clips, method="compose", padding=-0.35)
    total_dur = concatenated.duration
    bg_music = create_dark_ambient_audio(total_dur)
    final_audio = CompositeAudioClip([concatenated.audio, bg_music]).set_duration(total_dur)
    final_video = concatenated.set_audio(final_audio).set_duration(total_dur)
    
    output_video = "final_episode.mp4"
    final_video.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", threads=4)
    best_raw_img = valid_images_pool[len(valid_images_pool)//2] if valid_images_pool else None
    return output_video, "\n".join(chapters), best_raw_img

# 10. الرفع التلقائي للفيديو + تركيب الصورة المصغرة على يوتيوب
def upload_to_youtube(video_path, title, description, thumb_path=None):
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
    video_id = response.get("id")
    print(f"Uploaded video successfully! Video ID: {video_id}")
    
    if thumb_path and os.path.exists(thumb_path) and video_id:
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
            ).execute()
            print("Custom thumbnail uploaded and applied successfully!")
        except Exception as e:
            print(f"Thumbnail upload failed (Verify phone in YouTube Studio > Feature Eligibility): {e}")

# التشغيل الرئيسي
if __name__ == "__main__":
    with open(BIBLE_FILE, "r", encoding="utf-8") as f:
        bible = json.load(f)
        
    news = fetch_recent_disaster()
    print("Selected News:", news["title"])
    
    ep_num = bible["episode_count"] + 1
    script_data = generate_full_episode(news, bible)
    print(f"Total scenes generated: {len(script_data['scenes'])}")
    
    video_file, chapters_text, best_raw_img = build_video(script_data["scenes"], ep_num)
    
    thumb_file = create_custom_thumbnail(
        best_raw_img,
        script_data.get("thumbnail_hook", "SHADOW WAR"),
        ep_num
    )
    
    full_description = (
        f"Disclaimer: THE FRACTURE FILES is a fictional sci-fi anime drama inspired by global news for entertainment purposes.\n\n"
        f"📰 ORIGINAL NEWS EVENT:\n"
        f"• Headline: {news['title']}\n"
        f"• Date Reported: {news['date']}\n\n"
        f"👁️ WHAT HAPPENED IN THE SHADOWS (THE ARCHIVIST'S BRIEFING):\n"
        f"{script_data.get('shadow_vision', '')}\n\n"
        f"⏱️ EPISODE CHAPTERS:\n"
        f"{chapters_text}"
    )
    
    upload_to_youtube(video_file, script_data["youtube_title"], full_description, thumb_file)
    
    bible["episode_count"] = ep_num
    bible["war_status"] = script_data["updated_war_status"]
    bible["recent_episodes_summary"].append(f"Ep {ep_num}: {script_data['episode_summary']}")
    bible["recent_episodes_summary"] = bible["recent_episodes_summary"][-10:]
    
    with open(BIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(bible, f, indent=2)
