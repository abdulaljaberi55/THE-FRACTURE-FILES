import os
import json
import time
import asyncio
import random
import urllib.parse
from datetime import datetime, timezone
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageChops, ImageFilter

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

# 3. توليد السيناريو مع دمج الشخصية والمكان وسياق القصة وتحديد المزاج البصري
def generate_full_episode(news, bible):
    ep_num = bible["episode_count"] + 1
    char_sheets = bible.get("character_sheets", {})
    loc_sheets = bible.get("location_sheets", {})
    
    print("Writing Part 1/2 (Metadata, Thumbnail Hook + First 14 Scenes)...")
    part1_prompt = f"""
    You are the showrunner and anime art director for "{bible['series_title']}".
    SYNDICATES: {json.dumps(bible['syndicates'])}
    CHARACTER APPEARANCES: {json.dumps(char_sheets)}
    SECRET LOCATIONS: {json.dumps(loc_sheets)}
    WAR STATUS: {json.dumps(bible['war_status'])}
    RECENT SUMMARY: {bible['recent_episodes_summary'][-5:]}
    TODAY'S REAL NEWS: {news['title']} (Date: {news['date']})
    
    Write PART 1 (The Incident & Investigation) of Episode #{ep_num}, connecting today's real disaster to the shadow war.
    Generate EXACTLY 14 scenes for Part 1. Rotate between:
    - Character-in-Location scenes (6 scenes): Show a character (with their concise visual traits) actively investigating, infiltrating, or confronting rivals INSIDE a specific location matching the story context.
    - Story Location / Disaster Wide scenes (5 scenes): Wide panoramic view of today's disaster site or one of the SECRET LOCATIONS matching the plot.
    - Macro Evidence Close-Ups (3 scenes): Extreme close-up of a glowing syndicate emblem, blueprint, or energy anomaly.
    
    Each scene MUST have:
    - "speaker": Either "archivist" or "analyst" (use "analyst" for 3-4 scenes).
    - "mood": One of "crimson" (explosions, attacks, Aegis-Vortex), "cyan" (investigation, bunker, Seventh Meridian), "amber" (earthquakes, storms, Chronos-Gaia), "emerald" (ocean, Sunken Atlas), or "violet" (hacking, Silent Prism).
    - "narration": 15 to 19 words of punchy, dramatic English narration.
    - "image_prompt": Concise, vivid anime scene description (18 to 23 words, NO text in image) fusing character traits + action + exact location.
    
    Also provide:
    - "youtube_title": Dramatic episode title formatted as "Episode {ep_num}: [Short Punchy 4-5 Word Title]".
    - "thumbnail_hook": 2 to 3 bold uppercase shock words for the thumbnail (e.g. "NOT AN ACCIDENT", "SECRET ATTACK", "THEY PLANNED THIS").
    - "short_title": Catchy 5-word title for the YouTube Short teaser.
    - "shadow_vision": A compelling 2-paragraph intelligence briefing explaining "What Happened in the Shadows" behind today's news event.
    - "updated_war_status": Updated percentages (e.g. "54%", "47%") reflecting today's gains and losses for all 5 syndicates.
    
    OUTPUT STRICTLY JSON:
    {{
      "youtube_title": "Episode {ep_num}: ...",
      "thumbnail_hook": "...",
      "short_title": "...",
      "shadow_vision": "...",
      "episode_summary": "1-sentence summary of this episode",
      "updated_war_status": {json.dumps(bible['war_status'])},
      "scenes": [
        {{"speaker": "archivist", "mood": "cyan", "narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    meta = call_gemini_json(part1_prompt)
    part1_scenes = meta.get("scenes", [])
    time.sleep(4)

    print("Writing Part 2/2 (Next 14 Scenes + Action Climax)...")
    last_narration = part1_scenes[-1]["narration"] if part1_scenes else news["title"]
    part2_prompt = f"""
    Continue Episode #{ep_num} of "{bible['series_title']}" right after: "{last_narration}".
    CHARACTER APPEARANCES: {json.dumps(char_sheets)}
    SECRET LOCATIONS: {json.dumps(loc_sheets)}
    Write PART 2 (Rival Syndicate Sabotage, Tactical Clash & Cliffhanger).
    Generate EXACTLY 14 scenes for Part 2, rotating between Character-in-Location scenes, Location Wide scenes, and Macro Evidence Close-Ups.
    
    Each scene MUST have:
    - "speaker": Either "archivist" or "analyst" (use "analyst" for 3-4 scenes).
    - "mood": One of "crimson", "cyan", "amber", "emerald", or "violet".
    - "narration": 15 to 19 words of punchy, dramatic English narration.
    - "image_prompt": Concise, vivid anime scene description (18 to 23 words, NO text in image) fusing character traits + action + exact location.
    
    OUTPUT STRICTLY JSON:
    {{
      "scenes": [
        {{"speaker": "archivist", "mood": "crimson", "narration": "...", "image_prompt": "..."}}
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

# مولد خلفية تكتيكية احتياطية محلياً مع هرم متوهج
def generate_procedural_fallback_image(output_path, scene_idx):
    img = Image.new("RGB", (1280, 720), (6, 10, 20))
    draw = ImageDraw.Draw(img)
    for x in range(0, 1280, 40):
        draw.line([(x, 0), (x, 720)], fill=(12, 22, 38), width=1)
    for y in range(0, 720, 40):
        draw.line([(0, y), (1280, y)], fill=(12, 22, 38), width=1)
    draw.polygon([(920, 140), (1180, 580), (660, 580)], outline=(0, 220, 255), width=4)
    draw.polygon([(920, 210), (1110, 540), (730, 540)], outline=(255, 190, 40), width=2)
    img.save(output_path, quality=92)
    return True

# 5. محرك توليد صور الأنمي بدون قص النص
def generate_anime_image(prompt, output_path, scene_idx, is_thumbnail=False):
    clean_prompt = f"90s dark sci-fi anime keyframe, {prompt}, cinematic lighting, sharp lineart"
    encoded_prompt = urllib.parse.quote(clean_prompt[:420])
    seed = random.randint(1, 9999999)
    
    base_pollinations = "".join(["https://", "image.pollinations.ai", "/prompt/"])
    base_airforce = "".join(["https://", "api.airforce", "/v1/imagine2?prompt="])
    
    endpoints = [
        f"{base_pollinations}{encoded_prompt}?width=1280&height=720&seed={seed}&nologo=true&model=flux",
        f"{base_pollinations}{encoded_prompt}?width=1280&height=720&seed={seed+1}&nologo=true&model=turbo",
        f"{base_airforce}{encoded_prompt}&model=flux"
    ]
    endpoints = endpoints[scene_idx % len(endpoints):] + endpoints[:scene_idx % len(endpoints)]
    
    user_agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0"
    ]
    headers = {"User-Agent": user_agents[scene_idx % len(user_agents)]}
    
    max_tries = 3 if is_thumbnail else 2
    for url in endpoints[:max_tries]:
        try:
            res = requests.get(url, headers=headers, timeout=25)
            if res.status_code == 200 and len(res.content) > 7000 and b"<!DOCTYPE html>" not in res.content[:100]:
                with open(output_path, "wb") as f:
                    f.write(res.content)
                return True
        except Exception:
            pass
        time.sleep(2.5)
    return False

# رسم الأختام الرمزية المتوهجة للمنظمات الخمس بتصميم فني احترافي
def draw_glowing_syndicate_seals(base_rgba):
    glow_layer = Image.new("RGBA", base_rgba.size, (0, 0, 0, 0))
    g_draw = ImageDraw.Draw(glow_layer)
    
    seals = [
        (680, 625, (255, 50, 75, 255), "aegis"),      # مثلث الطاقة المزدوج الأحمر
        (805, 625, (255, 195, 35, 255), "chronos"),   # الساعة الرملية الذهبية
        (930, 625, (35, 235, 145, 255), "atlas"),     # رمح الأعماق الثلاثي الزمردي
        (1055, 625, (195, 85, 255, 255), "prism"),    # عين المنشور البنفسجية
        (1180, 625, (0, 230, 255, 255), "meridian")   # البوصلة النجمية السماوية
    ]
    
    for cx, cy, col, kind in seals:
        g_draw.ellipse([(cx-42, cy-42), (cx+42, cy+42)], fill=(6, 10, 18, 210), outline=col, width=3)
        g_draw.ellipse([(cx-35, cy-35), (cx+35, cy+35)], outline=(col[0], col[1], col[2], 140), width=1)
        
        if kind == "aegis":
            g_draw.polygon([(cx, cy-24), (cx+22, cy+16), (cx-22, cy+16)], outline=col, width=3)
            g_draw.polygon([(cx, cy+24), (cx+16, cy-10), (cx-16, cy-10)], outline=col, width=2)
        elif kind == "chronos":
            g_draw.polygon([(cx-18, cy-22), (cx+18, cy-22), (cx-18, cy+22), (cx+18, cy+22)], outline=col, width=3)
        elif kind == "atlas":
            g_draw.line([(cx, cy-24), (cx, cy+24)], fill=col, width=3)
            g_draw.line([(cx-16, cy-18), (cx-16, cy+2), (cx+16, cy+2), (cx+16, cy-18)], fill=col, width=3)
        elif kind == "prism":
            g_draw.polygon([(cx, cy-24), (cx+24, cy+18), (cx-24, cy+18)], outline=col, width=3)
            g_draw.ellipse([(cx-10, cy-2), (cx+10, cy+12)], outline=col, width=2)
            g_draw.ellipse([(cx-3, cy+2), (cx+3, cy+8)], fill=col)
        elif kind == "meridian":
            g_draw.polygon([(cx, cy-26), (cx+7, cy-7), (cx+26, cy), (cx+7, cy+7),
                            (cx, cy+26), (cx-7, cy+7), (cx-26, cy), (cx-7, cy-7)], outline=col, width=3)

    blurred_glow = glow_layer.filter(ImageFilter.GaussianBlur(radius=6))
    combined = Image.alpha_composite(base_rgba, blurred_glow)
    combined = Image.alpha_composite(combined, glow_layer)
    return combined

# 6. تصميم غلاف غامض احترافي (مكان غامض + هرم متوهج + شخصية غامضة + أختام المنظمات الخمس + رقم الملف فقط)
def create_custom_thumbnail(hook_text, ep_num, fallback_source_img=None):
    final_thumb = "episode_thumbnail.jpg"
    custom_art_path = os.path.join(TEMP_DIR, "thumb_pyramid_mystery.jpg")
    
    pyramid_prompt = (
        "mysterious dark misty landscape at night with a giant ancient cybernetic pyramid glowing with cyan and golden energy lines in the background, "
        "a shadowed hooded anime investigator with glowing cyan monocle standing in silhouette in the foreground right, "
        "dramatic volumetric fog, deep shadows, high contrast anime movie poster, no text"
    )
    print("Generating Mysterious Pyramid & Shadow Investigator art for Thumbnail...")
    art_ok = generate_anime_image(pyramid_prompt, custom_art_path, 99, is_thumbnail=True)
    source_img = custom_art_path if art_ok else fallback_source_img
    
    if not source_img or not os.path.exists(source_img):
        generate_procedural_fallback_image(custom_art_path, 0)
        source_img = custom_art_path
        
    img = Image.open(source_img).convert("RGB").resize((1280, 720))
    img = ImageEnhance.Contrast(img).enhance(1.28)
    img = ImageEnhance.Color(img).enhance(1.32)
    img = img.convert("RGBA")
    
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    for x in range(0, 720):
        alpha = int(240 * (1 - (x / 720) ** 1.4))
        draw.line([(x, 0), (x, 720)], fill=(4, 7, 15, alpha))
        
    for y in range(540, 720):
        alpha = int(190 * ((y - 540) / 180))
        draw.line([(0, y), (1280, y)], fill=(4, 7, 15, alpha))
        
    draw.rectangle([(0, 0), (1280, 720)], outline=(0, 225, 255, 240), width=8)
    
    # شارة رقم الملف فقط (FILE #001 // SECRET) بدون رقم الحلقة
    draw.rectangle([(42, 42), (490, 118)], fill=(220, 20, 45, 250), outline=(255, 255, 255, 200), width=2)
    
    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 36)
        font_series = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 22)
        font_hook = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 90)
    except Exception:
        font_badge = font_series = font_hook = ImageFont.load_default()
        
    draw.text((266, 80), f"FILE #{ep_num:03d} // SECRET", fill=(255, 255, 255, 255), font=font_badge, anchor="mm")
    draw.text((45, 150), "THE FRACTURE FILES // ARCHIVE", fill=(0, 235, 255, 255), font=font_series, anchor="lm")
    
    clean_hook = hook_text.upper().strip()[:24]
    words = clean_hook.split()
    if len(words) >= 2:
        mid = max(1, len(words) // 2)
        hook_lines = [" ".join(words[:mid]), " ".join(words[mid:])]
    else:
        hook_lines = [clean_hook]
        
    y_cursor = 275
    for idx, line in enumerate(hook_lines):
        text_color = (255, 220, 40, 255) if idx == 1 else (255, 255, 255, 255)
        draw.text(
            (45, y_cursor),
            line,
            fill=text_color,
            font=font_hook,
            anchor="lm",
            stroke_width=7,
            stroke_fill=(0, 0, 0, 255)
        )
        y_cursor += 110
        
    combined = Image.alpha_composite(img, overlay)
    combined = draw_glowing_syndicate_seals(combined).convert("RGB")
    combined.save(final_thumb, quality=95)
    return final_thumb
# تطبيق التلوين السينمائي التفاعلي حسب سياق المشهد والمنظمة
def apply_cinematic_mood_grading(pil_img, mood):
    mood_tints = {
        "crimson": (255, 195, 195),
        "cyan": (195, 240, 255),
        "amber": (255, 230, 185),
        "emerald": (190, 255, 225),
        "violet": (235, 200, 255)
    }
    tint_rgb = mood_tints.get(mood, (215, 240, 255))
    tint_layer = Image.new("RGB", pil_img.size, tint_rgb)
    graded = ImageChops.multiply(pil_img, tint_layer)
    graded = ImageEnhance.Contrast(graded).enhance(1.18)
    graded = ImageEnhance.Color(graded).enhance(1.15)
    return graded

# 7. إضافة واجهة استخباراتية (Anime HUD) + التلوين السينمائي للحلقة الرئيسية
def apply_anime_hud_overlay(img_path, subtitle_text, speaker, mood, scene_idx, total_scenes, ep_num, out_path):
    base_rgb = Image.open(img_path).convert("RGB").resize((1280, 720))
    graded_rgb = apply_cinematic_mood_grading(base_rgb, mood)
    img = graded_rgb.convert("RGBA")
    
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

# 8. تجهيز صورة طولية (1080x1920) لمقطع YouTube Shorts
def apply_vertical_short_overlay(img_path, subtitle_text, ep_num, out_path):
    img = Image.open(img_path).convert("RGBA")
    target_w, target_h = 1080, 1920
    scale = target_h / img.height
    new_w = int(img.width * scale)
    img_resized = img.resize((new_w, target_h))
    left = (new_w - target_w) // 2
    img_cropped = img_resized.crop((left, 0, left + target_w, target_h))
    
    overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    draw.rectangle([(0, 0), (target_w, 220)], fill=(5, 10, 18, 210))
    draw.rectangle([(40, 1180), (target_w - 40, 1480)], fill=(5, 10, 18, 200))
    draw.rectangle([(0, 1700), (target_w, target_h)], fill=(5, 10, 18, 220))
    
    try:
        font_top = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 34)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
        font_cta = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except Exception:
        font_top = font_sub = font_cta = ImageFont.load_default()
        
    draw.text((540, 130), f"THE FRACTURE FILES // FILE #{ep_num:03d}", fill=(0, 225, 255, 255), font=font_top, anchor="mm")
    
    words = subtitle_text.split()
    chunk = max(1, (len(words) + 2) // 3)
    lines = [" ".join(words[i:i+chunk]) for i in range(0, len(words), chunk)][:3]
    
    y_pos = 1245
    for i, line in enumerate(lines):
        color = (0, 230, 255, 255) if i == 1 else (255, 255, 255, 255)
        draw.text((540, y_pos), line, fill=color, font=font_sub, anchor="mm")
        y_pos += 75
        
    draw.text((540, 1765), "FULL FILE ON CHANNEL ▲", fill=(255, 85, 105, 255), font=font_cta, anchor="mm")
    
    combined = Image.alpha_composite(img_cropped, overlay).convert("RGB")
    combined.save(out_path, quality=92)

# 9. تصميم شاشة ميزان القوى التكتيكية الختامية (War Map Outro)
def create_war_map_outro_image(war_status, ep_num, out_path):
    img = Image.new("RGB", (1280, 720), (6, 10, 18))
    draw = ImageDraw.Draw(img)
    
    for gx in range(0, 1280, 64):
        draw.line([(gx, 0), (gx, 720)], fill=(12, 24, 38), width=1)
    for gy in range(0, 720, 64):
        draw.line([(0, gy), (1280, gy)], fill=(12, 24, 38), width=1)
        
    draw.rectangle([(30, 30), (1250, 690)], outline=(0, 220, 255), width=3)
    
    try:
        font_header = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 34)
        font_name = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
        font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24)
    except Exception:
        font_header = font_name = font_footer = ImageFont.load_default()
        
    draw.text((640, 80), f"SHADOW WAR BALANCE // POST-FILE #{ep_num:03d}", fill=(0, 230, 255), font=font_header, anchor="mm")
    
    colors = [
        (255, 65, 85),
        (255, 185, 40),
        (40, 225, 140),
        (185, 95, 255),
        (0, 215, 255)
    ]
    
    y_bar = 165
    for idx, (syndicate, pct_str) in enumerate(war_status.items()):
        try:
            pct = int(str(pct_str).replace("%", "").strip())
        except Exception:
            pct = 50
        pct = max(5, min(100, pct))
        col = colors[idx % len(colors)]
        
        draw.text((80, y_bar + 18), syndicate.upper(), fill=(240, 245, 255), font=font_name, anchor="lm")
        draw.text((1200, y_bar + 18), f"{pct}%", fill=col, font=font_name, anchor="rm")
        
        draw.rectangle([(520, y_bar + 4), (1110, y_bar + 34)], fill=(18, 28, 42), outline=(45, 65, 90), width=2)
        bar_w = int(590 * (pct / 100.0))
        draw.rectangle([(520, y_bar + 4), (520 + bar_w, y_bar + 34)], fill=col)
        y_bar += 85
        
    draw.rectangle([(180, 605), (1100, 660)], fill=(210, 25, 45))
    draw.text((640, 632), "NEXT CLASSIFIED FILE DECRYPTING IN 24 HOURS // SUBSCRIBE", fill=(255, 255, 255), font=font_footer, anchor="mm")
    
    img.save(out_path, quality=95)
    return out_path
# 10. توليد الموسيقى الخلفية + المؤثرات الصوتية الدرامية
def create_cinematic_soundtrack(duration, analyst_timestamps):
    sample_rate = 22050
    total_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, total_samples, endpoint=False, dtype=np.float32)
    
    wave = (0.5 * np.sin(2 * np.pi * 55 * t) +
            0.3 * np.sin(2 * np.pi * 82.41 * t) +
            0.2 * np.sin(2 * np.pi * 110 * t))
    pulse = 0.7 + 0.3 * np.sin(2 * np.pi * 0.25 * t)
    mix = (0.042 * wave * pulse).astype(np.float32)
    
    boom_len = min(total_samples, int(sample_rate * 2.5))
    bt = np.linspace(0, 2.5, boom_len, endpoint=False, dtype=np.float32)
    boom_freq = 95 * np.exp(-1.5 * bt) + 32
    boom = 0.18 * np.sin(2 * np.pi * boom_freq * bt) * np.exp(-1.8 * bt)
    mix[:boom_len] += boom
    
    ping_len = int(sample_rate * 0.7)
    pt = np.linspace(0, 0.7, ping_len, endpoint=False, dtype=np.float32)
    ping = 0.09 * np.sin(2 * np.pi * 1320 * pt) * np.exp(-6.0 * pt)
    
    for ts in analyst_timestamps:
        start_idx = int(ts * sample_rate)
        end_idx = min(total_samples, start_idx + ping_len)
        if end_idx > start_idx:
            mix[start_idx:end_idx] += ping[:end_idx - start_idx]
            
    outro_start = max(0, total_samples - int(sample_rate * 5.0))
    if total_samples > outro_start:
        ot = np.linspace(0, (total_samples - outro_start) / sample_rate, total_samples - outro_start, endpoint=False, dtype=np.float32)
        beep = 0.06 * np.sin(2 * np.pi * 880 * ot) * (np.sin(2 * np.pi * 1.5 * ot) > 0.7)
        mix[outro_start:] += beep
        
    stereo = np.column_stack((mix, mix))
    return AudioArrayClip(stereo, fps=sample_rate).set_duration(duration)

def format_timestamp(seconds):
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"

# 11. المونتاج السينمائي للحلقة الرئيسية + شاشة ميزان القوى + الشورتس
def build_videos(scenes, ep_num, updated_war_status):
    clips = []
    valid_images_pool = []
    short_candidates = []
    analyst_timestamps = []
    unique_count = 0
    current_time = 0.0
    chapters = ["00:00 The Incident & Cover Story"]
    
    for idx, scene in enumerate(scenes):
        print(f"Rendering scene {idx+1}/{len(scenes)}...")
        speaker = scene.get("speaker", "archivist")
        mood = scene.get("mood", "cyan")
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
            generate_procedural_fallback_image(raw_img_path, idx)
            valid_images_pool.append(raw_img_path)
            
        if speaker == "analyst":
            analyst_timestamps.append(current_time)
            
        short_candidates.append({
            "idx": idx,
            "raw_img": raw_img_path,
            "audio": audio_path,
            "narration": scene["narration"]
        })
            
        if idx == 7:
            chapters.append(f"{format_timestamp(current_time)} Intercepted Intel & Clues")
        elif idx == 14:
            chapters.append(f"{format_timestamp(current_time)} Rival Syndicate Sabotage")
        elif idx == 22:
            chapters.append(f"{format_timestamp(current_time)} Shadow War Escalation")
            
        apply_anime_hud_overlay(raw_img_path, scene["narration"], speaker, mood, idx, len(scenes), ep_num, final_img_path)
        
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
        time.sleep(3.5)
        
    chapters.append(f"{format_timestamp(current_time)} Shadow War Balance Update")
    outro_img_path = os.path.join(TEMP_DIR, "war_map_outro.jpg")
    create_war_map_outro_image(updated_war_status, ep_num, outro_img_path)
    outro_clip = (ImageClip(outro_img_path)
                  .set_duration(5.5)
                  .resize(lambda t: 1.0 + 0.04 * (t / 5.5))
                  .set_position("center")
                  .crossfadein(0.4))
    clips.append(outro_clip)
        
    print(f"Total unique images generated: {unique_count}/{len(scenes)}")
    concatenated = concatenate_videoclips(clips, method="compose", padding=-0.35)
    total_dur = concatenated.duration
    
    bg_soundtrack = create_cinematic_soundtrack(total_dur, analyst_timestamps)
    audio_tracks = [bg_soundtrack]
    if concatenated.audio is not None:
        audio_tracks.insert(0, concatenated.audio)
    final_audio = CompositeAudioClip(audio_tracks).set_duration(total_dur)
    final_video = concatenated.set_audio(final_audio).set_duration(total_dur)
    
    output_video = "final_episode.mp4"
    final_video.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", threads=4)
    
    short_output = None
    if len(short_candidates) >= 6:
        print("Building 9:16 YouTube Short teaser...")
        selected_for_short = short_candidates[:3] + short_candidates[-3:]
        short_clips = []
        for s_idx, item in enumerate(selected_for_short):
            v_img_path = os.path.join(TEMP_DIR, f"short_img_{s_idx}.jpg")
            apply_vertical_short_overlay(item["raw_img"], item["narration"], ep_num, v_img_path)
            s_audio = AudioFileClip(item["audio"])
            s_dur = s_audio.duration + 0.15
            s_clip = (ImageClip(v_img_path)
                      .set_duration(s_dur)
                      .resize(lambda t: 1.0 + 0.06 * (t / s_dur))
                      .set_position("center")
                      .set_audio(s_audio))
            short_clips.append(s_clip)
            
        short_concat = concatenate_videoclips(short_clips, method="compose")
        s_total = short_concat.duration
        s_music = create_cinematic_soundtrack(s_total, [])
        s_tracks = [s_music]
        if short_concat.audio is not None:
            s_tracks.insert(0, short_concat.audio)
        s_final_audio = CompositeAudioClip(s_tracks).set_duration(s_total)
        s_final_video = short_concat.set_audio(s_final_audio).set_duration(s_total)
        
        short_output = "final_short.mp4"
        s_final_video.write_videofile(short_output, fps=24, codec="libx264", audio_codec="aac", threads=4)
        
    best_raw_img = valid_images_pool[len(valid_images_pool)//2] if valid_images_pool else None
    return output_video, short_output, "\n".join(chapters), best_raw_img
# 12. الرفع التلقائي على يوتيوب
def upload_to_youtube(video_path, title, description, tags, thumb_path=None):
    if not YOUTUBE_TOKEN_JSON or not video_path or not os.path.exists(video_path):
        return None
    creds_data = json.loads(YOUTUBE_TOKEN_JSON)
    creds = Credentials.from_authorized_user_info(creds_data)
    youtube = build("youtube", "v3", credentials=creds)
    
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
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
    print(f"Uploaded successfully! Video ID: {video_id}")
    
    if thumb_path and os.path.exists(thumb_path) and video_id:
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
            ).execute()
            print("Custom thumbnail uploaded successfully!")
        except Exception as e:
            print(f"Thumbnail upload note: {e}")
    return video_id

# التشغيل الرئيسي
if __name__ == "__main__":
    with open(BIBLE_FILE, "r", encoding="utf-8") as f:
        bible = json.load(f)
        
    news = fetch_recent_disaster()
    print("Selected News:", news["title"])
    
    ep_num = bible["episode_count"] + 1
    script_data = generate_full_episode(news, bible)
    print(f"Total scenes generated: {len(script_data['scenes'])}")
    
    # توليد الغلاف الغامض مع الهرم وأختام المنظمات الخمس المتوهجة ورقم الملف أولاً
    thumb_file = create_custom_thumbnail(
        script_data.get("thumbnail_hook", "NOT AN ACCIDENT"),
        ep_num
    )
    time.sleep(3.5)
    
    updated_status = script_data.get("updated_war_status", bible["war_status"])
    
    main_video, short_video, chapters_text, best_raw_img = build_videos(
        script_data["scenes"], ep_num, updated_status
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
    
    # 1. رفع الحلقة الرئيسية
    main_id = upload_to_youtube(
        main_video,
        script_data["youtube_title"],
        full_description,
        ["anime", "conspiracy", "mystery", "sci-fi", "shadow war", "thriller"],
        thumb_file
    )
    
    # 2. رفع مقطع YouTube Short بشكل آمن
    if short_video and main_id:
        try:
            time.sleep(5)
            main_link = "".join(["https://", "youtu.be/", main_id])
            short_title = f"{script_data.get('short_title', 'The Shadow Conspiracy')} | File #{ep_num:03d} #Shorts"
            short_desc = (
                f"Watch the full decoded intelligence file here: {main_link}\n\n"
                f"📰 Based on: {news['title']} ({news['date']})\n"
                f"#Shorts #Anime #Conspiracy #SciFi #Mystery #TheFractureFiles"
            )
            upload_to_youtube(
                short_video,
                short_title,
                short_desc,
                ["Shorts", "anime", "conspiracy", "mystery", "sci-fi"]
            )
        except Exception as e:
            print(f"Short upload skipped due to daily limit: {e}")
    
    bible["episode_count"] = ep_num
    bible["war_status"] = updated_status
    bible["recent_episodes_summary"].append(f"Ep {ep_num}: {script_data['episode_summary']}")
    bible["recent_episodes_summary"] = bible["recent_episodes_summary"][-10:]
    
    with open(BIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(bible, f, indent=2)
