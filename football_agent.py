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
BIBLE_FILE = "football_bible.json"
TEMP_DIR = "temp_football_media"
os.makedirs(TEMP_DIR, exist_ok=True)

client = genai.Client(api_key=GEMINI_API_KEY)

# 2. جلب أحدث أخبار كرة القدم والمنتخبات حول العالم خلال آخر 24 ساعة (مع منع التكرار)
def fetch_global_football_news(recent_topics=None):
    recent_text = " ".join(recent_topics or []).lower()
    queries = [
        "football match drama OR comeback OR Champions League",
        "football transfer news OR blockbuster signing OR superstar",
        "World Cup OR national team OR international football clash",
        "Premier League OR La Liga OR Serie A OR Saudi Pro League star"
    ]
    random.shuffle(queries)
    base_news_url = "".join(["https://", "https://google.com", "/rss/search?q="])
    today_str = datetime.now(timezone.utc).strftime("%B %d, %Y")

    for q in queries:
        encoded_q = urllib.parse.quote(f"{q} when:1d")
        rss_url = f"{base_news_url}{encoded_q}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(rss_url)
        for entry in feed.entries[:5]:
            if entry.title[:25].lower() not in recent_text:
                pub_date = entry.get("published", today_str)
                return {
                    "title": entry.title,
                    "date": pub_date,
                    "summary": entry.get("summary", entry.title),
                    "link": entry.link
                }
    return {
        "title": "Global Football Superstars & National Teams Clash in High-Stakes Tactical Showdown",
        "date": today_str,
        "summary": "World-famous football stars and national team icons face off in dramatic transfer and tactical battles.",
        "link": "Global Football Wire"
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

# 3. توليد السيناريو الكروي مع شرح تفصيلي للخبر وتفاصيل الموضوع لوصف اليوتيوب
def generate_football_episode(news, bible):
    ep_num = bible["episode_count"] + 1
    
    print("Writing Part 1/2 (Full News Explanation, Topic Details & First 14 Scenes)...")
    part1_prompt = f"""
    You are the lead showrunner and sports anime art director for "{bible['series_title']}".
    RECENT EPISODES: {bible['recent_topics'][-5:]}
    TODAY'S GLOBAL FOOTBALL NEWS: {news['title']} (Date: {news['date']})
    NEWS SUMMARY: {news['summary']}
    
    Create Episode #{ep_num} combining:
    1. Match Drama & Rivalry (Blue Lock sports anime intensity)
    2. Transfer Radar & Backstage Secrets
    3. Quick Tactical Breakdown
    
    Generate EXACTLY 14 scenes for Part 1.
    VISUAL DIRECTION RULES (CRITICAL):
    - Every scene MUST feature famous football stars or iconic national team players interacting inside breathtaking, surreal, fantasy football stadiums.
    - Rotate between dramatic close-ups of famous national team stars, intense 1v1 player duels, and wide shots of fantasy stadiums.
    
    Each scene MUST have:
    - "speaker": Either "tactician" (main male narrator) or "scout" (female transfer/data insider, use for 3-4 scenes).
    - "mood": One of "emerald", "crimson", "cyan", or "amber".
    - "narration": 15 to 19 words of punchy, high-energy English sports commentary.
    - "image_prompt": Vivid sports anime keyframe description (20 to 26 words, NO text in image) naming famous football players/national team stars + fantasy stadium setting.
    
    Also provide for the YouTube Video Description & Thumbnail:
    - "youtube_title": High-CTR magnetic English title (e.g. "The Secret Tactical Trap That Shocked Football | File #{ep_num:03d}").
    - "featured_star": The exact name and jersey theme of the most famous football player connected to today's news.
    - "thumbnail_hook": 2 to 3 bold uppercase shock words (e.g. "UNSTOPPABLE", "SECRET DEAL", "TACTICAL TRAP").
    - "thumbnail_setting": A vivid 15-word description of a breathtaking fantasy football stadium matching today's story.
    - "short_title": Catchy 5-word title for the YouTube Short teaser.
    - "news_story_details": A detailed, engaging 2-paragraph explanation of today's real football news event, who is involved (players, clubs, national teams), what happened on and off the pitch, and why it matters globally.
    - "tactical_briefing": A 2-paragraph deep dive into the Match Drama, Transfer Radar rumors, and Tactical Breakdown behind this story.
    - "tactical_metrics": 4 key performance/radar metrics (0-100) for the outro pitch radar.
    
    OUTPUT STRICTLY JSON:
    {{
      "youtube_title": "...",
      "featured_star": "...",
      "thumbnail_hook": "...",
      "thumbnail_setting": "...",
      "short_title": "...",
      "news_story_details": "...",
      "tactical_briefing": "...",
      "episode_summary": "1-sentence summary of this episode",
      "tactical_metrics": {{"Pressing Intensity": 88, "Transfer Radar": 92, "Tactical Control": 84, "Drama Index": 95}},
      "scenes": [
        {{"speaker": "tactician", "mood": "emerald", "narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    meta = call_gemini_json(part1_prompt)
    part1_scenes = meta.get("scenes", [])
    time.sleep(4)

    print("Writing Part 2/2 (National Team Icons, Fantasy Arenas & Climax)...")
    last_narration = part1_scenes[-1]["narration"] if part1_scenes else news["title"]
    part2_prompt = f"""
    Continue Episode #{ep_num} of "{bible['series_title']}" right after: "{last_narration}".
    Write PART 2 covering Transfer Radar revelations, Tactical Breakdown, and dramatic closing verdict.
    Generate EXACTLY 14 scenes for Part 2.
    Every scene MUST combine famous football players / iconic national team stars in dramatic poses with breathtaking fantasy football stadiums.
    
    Each scene MUST have:
    - "speaker": Either "tactician" or "scout" (use "scout" for 3-4 scenes).
    - "mood": One of "emerald", "crimson", "cyan", or "amber".
    - "narration": 15 to 19 words of punchy, dramatic English sports storytelling.
    - "image_prompt": Vivid sports anime keyframe description (20 to 26 words, NO text in image) featuring famous football stars and fantasy stadiums.
    
    OUTPUT STRICTLY JSON:
    {{
      "scenes": [
        {{"speaker": "tactician", "mood": "cyan", "narration": "...", "image_prompt": "..."}}
      ]
    }}
    """
    part2_data = call_gemini_json(part2_prompt)
    meta["scenes"] = part1_scenes + part2_data.get("scenes", [])
    return meta
# 4. توليد الصوت المتنوع (معلق تكتيكي + كشافة ميركاتو)
async def generate_voice(text, output_path, speaker="tactician"):
    if speaker == "scout":
        voices = ["en-US-AriaNeural", "en-US-JennyNeural"]
    else:
        voices = ["en-US-ChristopherNeural", "en-US-GuyNeural"]
        
    for attempt in range(5):
        voice = voices[attempt % len(voices)]
        try:
            communicate = edge_tts.Communicate(text, voice, rate="-2%", max_retries=3, retry_delay=2.0)
            await communicate.save(output_path)
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                return True
        except Exception:
            await asyncio.sleep(2 * (attempt + 1))
    return False

# مولد خلفية ملعب تكتيكي احتياطي محلياً
def generate_procedural_pitch_image(output_path, scene_idx):
    img = Image.new("RGB", (1280, 720), (6, 16, 14))
    draw = ImageDraw.Draw(img)
    accents = [(35, 235, 145), (0, 220, 255), (255, 195, 35), (255, 65, 85)]
    col = accents[scene_idx % len(accents)]
    
    draw.rectangle([(120, 80), (1160, 640)], outline=col, width=3)
    draw.line([(640, 80), (640, 640)], fill=col, width=2)
    draw.ellipse([(530, 250), (750, 470)], outline=col, width=2)
    draw.rectangle([(120, 220), (260, 500)], outline=col, width=2)
    draw.rectangle([(1020, 220), (1160, 500)], outline=col, width=2)
    img.save(output_path, quality=92)
    return True

# 5. محرك توليد صور الأنيمي الرياضي
def generate_anime_image(prompt, output_path, scene_idx, is_thumbnail=False):
    clean_prompt = f"Blue Lock sports anime keyframe, {prompt}, epic stadium floodlights, sharp lineart, 4k"
    encoded_prompt = urllib.parse.quote(clean_prompt[:430])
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

# رسم 4 رموز تكتيكية متوهجة لأقسام الحلقة
def draw_football_intel_badges(base_rgba):
    glow_layer = Image.new("RGBA", base_rgba.size, (0, 0, 0, 0))
    g_draw = ImageDraw.Draw(glow_layer)
    
    badges = [
        (740, 625, (35, 235, 145, 255), "DRAMA"),
        (885, 625, (255, 195, 35, 255), "RADAR"),
        (1030, 625, (0, 225, 255, 255), "TACTICS"),
        (1175, 625, (255, 65, 85, 255), "STARS")
    ]
    try:
        font_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 18)
    except Exception:
        font_tag = ImageFont.load_default()
        
    for cx, cy, col, label in badges:
        g_draw.rounded_rectangle([(cx-58, cy-24), (cx+58, cy+24)], radius=8, fill=(6, 12, 20, 220), outline=col, width=3)
        g_draw.text((cx, cy), label, fill=col, font=font_tag, anchor="mm")
        
    blurred = glow_layer.filter(ImageFilter.GaussianBlur(radius=4))
    combined = Image.alpha_composite(base_rgba, blurred)
    combined = Image.alpha_composite(combined, glow_layer)
    return combined

# 6. تصميم صورة مصغرة احترافية تبرز نجم كرة القدم المشهور داخل ملعب خيالي
def create_football_thumbnail(hook_text, featured_star, setting_desc, ep_num, fallback_source_img=None):
    final_thumb = "football_thumbnail.jpg"
    custom_art_path = os.path.join(TEMP_DIR, "thumb_football_star.jpg")
    
    star_prompt = (
        f"heroic close-up sports anime portrait of famous football superstar {featured_star} standing on the right side, "
        f"background of {setting_desc}, glowing energy aura, intense determined expression, "
        "dramatic stadium rim lighting, high contrast sports anime poster masterpiece, no text"
    )
    print(f"Generating Famous Football Star Thumbnail ({featured_star})...")
    art_ok = generate_anime_image(star_prompt, custom_art_path, 88, is_thumbnail=True)
    source_img = custom_art_path if art_ok else fallback_source_img
    
    if not source_img or not os.path.exists(source_img):
        generate_procedural_pitch_image(custom_art_path, 0)
        source_img = custom_art_path
        
    img = Image.open(source_img).convert("RGB").resize((1280, 720))
    img = ImageEnhance.Contrast(img).enhance(1.28)
    img = ImageEnhance.Color(img).enhance(1.35)
    img = img.convert("RGBA")
    
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    for x in range(0, 720):
        alpha = int(242 * (1 - (x / 720) ** 1.35))
        draw.line([(x, 0), (x, 720)], fill=(5, 10, 16, alpha))
        
    draw.rectangle([(0, 0), (1280, 720)], outline=(35, 235, 145, 245), width=8)
    draw.rectangle([(42, 42), (510, 118)], fill=(220, 25, 55, 250), outline=(255, 255, 255, 210), width=2)
    
    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 34)
        font_series = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 22)
        font_hook = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 90)
    except Exception:
        font_badge = font_series = font_hook = ImageFont.load_default()
        
    draw.text((276, 80), f"PITCH FILE #{ep_num:03d} // LIVE", fill=(255, 255, 255, 255), font=font_badge, anchor="mm")
    draw.text((45, 150), "PITCH PROTOCOL // GLOBAL STARS", fill=(35, 235, 145, 255), font=font_series, anchor="lm")
    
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
    combined = draw_football_intel_badges(combined).convert("RGB")
    combined.save(final_thumb, quality=95)
    return final_thumb
# تطبيق التلوين السينمائي حسب سياق المشهد
def apply_cinematic_mood_grading(pil_img, mood):
    mood_tints = {
        "emerald": (195, 255, 225),
        "crimson": (255, 195, 195),
        "cyan": (195, 240, 255),
        "amber": (255, 235, 190)
    }
    tint_rgb = mood_tints.get(mood, (205, 250, 230))
    tint_layer = Image.new("RGB", pil_img.size, tint_rgb)
    graded = ImageChops.multiply(pil_img, tint_layer)
    graded = ImageEnhance.Contrast(graded).enhance(1.18)
    graded = ImageEnhance.Color(graded).enhance(1.16)
    return graded

# 7. إضافة واجهة البث التكتيكي (Tactical Sports HUD) للحلقة الرئيسية
def apply_football_hud_overlay(img_path, subtitle_text, speaker, mood, scene_idx, total_scenes, ep_num, out_path):
    base_rgb = Image.open(img_path).convert("RGB").resize((1280, 720))
    graded_rgb = apply_cinematic_mood_grading(base_rgb, mood)
    img = graded_rgb.convert("RGBA")
    
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    draw.rectangle([(0, 0), (1280, 48)], fill=(5, 12, 18, 235))
    draw.rectangle([(0, 608), (1280, 720)], fill=(5, 12, 18, 230))
    
    accent = (255, 195, 35, 220) if speaker == "scout" else (35, 235, 145, 220)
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
        
    source_tag = "MERCATO SCOUT // INSIDER" if speaker == "scout" else "THE TACTICIAN // LIVE FEED"
    hud_left = f"PITCH PROTOCOL // FILE #{ep_num:03d}  |  CAM {scene_idx+1:02d}/{total_scenes:02d}"
    draw.text((30, 24), hud_left, fill=(35, 235, 145, 240), font=font_hud, anchor="lm")
    draw.text((1250, 24), source_tag, fill=accent, font=font_hud, anchor="rm")
    
    for b in range(14):
        bar_h = random.randint(6, 26)
        bx = 40 + (b * 8)
        draw.rectangle([(bx, 595 - bar_h), (bx + 4, 595)], fill=accent)
    
    words = subtitle_text.split()
    mid = len(words) // 2
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:])
    
    sub_color = (255, 215, 70, 255) if speaker == "scout" else (35, 240, 155, 255)
    draw.text((640, 642), line1, fill=(245, 250, 255, 255), font=font_sub, anchor="mm")
    draw.text((640, 678), line2, fill=sub_color, font=font_sub, anchor="mm")
    
    combined = Image.alpha_composite(img, overlay).convert("RGB")
    combined.save(out_path, quality=92)

# 8. تجهيز صورة طولية (1080x1920) لمقطع YouTube Shorts الرياضي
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
    
    draw.rectangle([(0, 0), (target_w, 220)], fill=(5, 12, 18, 215))
    draw.rectangle([(40, 1180), (target_w - 40, 1480)], fill=(5, 12, 18, 205))
    draw.rectangle([(0, 1700), (target_w, target_h)], fill=(5, 12, 18, 225))
    
    try:
        font_top = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 34)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
        font_cta = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except Exception:
        font_top = font_sub = font_cta = ImageFont.load_default()
        
    draw.text((540, 130), f"PITCH PROTOCOL // FILE #{ep_num:03d}", fill=(35, 235, 145, 255), font=font_top, anchor="mm")
    
    words = subtitle_text.split()
    chunk = max(1, (len(words) + 2) // 3)
    lines = [" ".join(words[i:i+chunk]) for i in range(0, len(words), chunk)][:3]
    
    y_pos = 1245
    for i, line in enumerate(lines):
        color = (35, 235, 145, 255) if i == 1 else (255, 255, 255, 255)
        draw.text((540, y_pos), line, fill=color, font=font_sub, anchor="mm")
        y_pos += 75
        
    draw.text((540, 1765), "FULL TACTICAL FILE ON CHANNEL ▲", fill=(255, 85, 105, 255), font=font_cta, anchor="mm")
    
    combined = Image.alpha_composite(img_cropped, overlay).convert("RGB")
    combined.save(out_path, quality=92)

# 9. تصميم لوحة الرادار التكتيكية الختامية (Tactical Radar Outro)
def create_tactical_outro_image(metrics, ep_num, out_path):
    img = Image.new("RGB", (1280, 720), (5, 14, 16))
    draw = ImageDraw.Draw(img)
    
    draw.rectangle([(60, 60), (1220, 660)], outline=(18, 55, 48), width=3)
    draw.line([(640, 60), (640, 660)], fill=(18, 55, 48), width=2)
    draw.ellipse([(540, 260), (740, 460)], outline=(18, 55, 48), width=2)
    
    try:
        font_header = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 34)
        font_name = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
        font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 24)
    except Exception:
        font_header = font_name = font_footer = ImageFont.load_default()
        
    draw.text((640, 95), f"TACTICAL RADAR & MERCATO INDEX // FILE #{ep_num:03d}", fill=(35, 235, 145), font=font_header, anchor="mm")
    
    colors = [(35, 235, 145), (255, 195, 35), (0, 220, 255), (255, 70, 90)]
    y_bar = 185
    for idx, (label, val) in enumerate(list(metrics.items())[:4]):
        try:
            score = max(10, min(100, int(val)))
        except Exception:
            score = 85
        col = colors[idx % len(colors)]
        
        draw.text((110, y_bar + 18), str(label).upper(), fill=(245, 250, 255), font=font_name, anchor="lm")
        draw.text((1170, y_bar + 18), f"{score}/100", fill=col, font=font_name, anchor="rm")
        
        draw.rectangle([(520, y_bar + 4), (1050, y_bar + 34)], fill=(14, 28, 34), outline=(40, 80, 85), width=2)
        bar_w = int(530 * (score / 100.0))
        draw.rectangle([(520, y_bar + 4), (520 + bar_w, y_bar + 34)], fill=col)
        y_bar += 95
        
    draw.rectangle([(180, 585), (1100, 640)], fill=(215, 25, 50))
    draw.text((640, 612), "NEW GLOBAL FOOTBALL INTEL EVERY DAY // SUBSCRIBE", fill=(255, 255, 255), font=font_footer, anchor="mm")
    
    img.save(out_path, quality=95)
    return out_path
# 10. توليد الموسيقى الخلفية الحماسية + مؤثر نبضة تكتيكية
def create_sports_soundtrack(duration, scout_timestamps):
    sample_rate = 22050
    total_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, total_samples, endpoint=False, dtype=np.float32)
    
    wave = (0.5 * np.sin(2 * np.pi * 65.41 * t) +
            0.3 * np.sin(2 * np.pi * 98.00 * t) +
            0.2 * np.sin(2 * np.pi * 130.81 * t))
    beat = 0.65 + 0.35 * np.sin(2 * np.pi * 1.8 * t)
    mix = (0.042 * wave * beat).astype(np.float32)
    
    boom_len = min(total_samples, int(sample_rate * 2.0))
    bt = np.linspace(0, 2.0, boom_len, endpoint=False, dtype=np.float32)
    boom_freq = 110 * np.exp(-1.6 * bt) + 38
    boom = 0.18 * np.sin(2 * np.pi * boom_freq * bt) * np.exp(-1.8 * bt)
    mix[:boom_len] += boom
    
    ping_len = int(sample_rate * 0.6)
    pt = np.linspace(0, 0.6, ping_len, endpoint=False, dtype=np.float32)
    ping = 0.085 * np.sin(2 * np.pi * 1480 * pt) * np.exp(-6.5 * pt)
    
    for ts in scout_timestamps:
        start_idx = int(ts * sample_rate)
        end_idx = min(total_samples, start_idx + ping_len)
        if end_idx > start_idx:
            mix[start_idx:end_idx] += ping[:end_idx - start_idx]
            
    stereo = np.column_stack((mix, mix))
    return AudioArrayClip(stereo, fps=sample_rate).set_duration(duration)

def format_timestamp(seconds):
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"

# 11. المونتاج السينمائي للحلقة الكروية + لوحة الرادار + الشورتس
def build_football_videos(scenes, ep_num, tactical_metrics):
    clips = []
    valid_images_pool = []
    short_candidates = []
    scout_timestamps = []
    unique_count = 0
    current_time = 0.0
    chapters = ["00:00 Match Drama & Headlines"]
    
    for idx, scene in enumerate(scenes):
        print(f"Rendering football scene {idx+1}/{len(scenes)}...")
        speaker = scene.get("speaker", "tactician")
        mood = scene.get("mood", "emerald")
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
            generate_procedural_pitch_image(raw_img_path, idx)
            valid_images_pool.append(raw_img_path)
            
        if speaker == "scout":
            scout_timestamps.append(current_time)
            
        short_candidates.append({
            "idx": idx,
            "raw_img": raw_img_path,
            "audio": audio_path,
            "narration": scene["narration"]
        })
            
        if idx == 7:
            chapters.append(f"{format_timestamp(current_time)} Backstage Secrets & Locker Room")
        elif idx == 14:
            chapters.append(f"{format_timestamp(current_time)} Transfer Radar Intel")
        elif idx == 21:
            chapters.append(f"{format_timestamp(current_time)} Quick Tactical Breakdown")
            
        apply_football_hud_overlay(raw_img_path, scene["narration"], speaker, mood, idx, len(scenes), ep_num, final_img_path)
        
        audio_clip = AudioFileClip(audio_path)
        dur = audio_clip.duration + 0.22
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
        
    chapters.append(f"{format_timestamp(current_time)} Tactical Radar & Mercato Index")
    outro_img_path = os.path.join(TEMP_DIR, "tactical_radar_outro.jpg")
    create_tactical_outro_image(tactical_metrics, ep_num, outro_img_path)
    outro_clip = (ImageClip(outro_img_path)
                  .set_duration(5.5)
                  .resize(lambda t: 1.0 + 0.04 * (t / 5.5))
                  .set_position("center")
                  .crossfadein(0.4))
    clips.append(outro_clip)
        
    print(f"Total unique football images generated: {unique_count}/{len(scenes)}")
    concatenated = concatenate_videoclips(clips, method="compose", padding=-0.35)
    total_dur = concatenated.duration
    
    bg_soundtrack = create_sports_soundtrack(total_dur, scout_timestamps)
    audio_tracks = [bg_soundtrack]
    if concatenated.audio is not None:
        audio_tracks.insert(0, concatenated.audio)
    final_audio = CompositeAudioClip(audio_tracks).set_duration(total_dur)
    final_video = concatenated.set_audio(final_audio).set_duration(total_dur)
    
    output_video = "final_football_episode.mp4"
    final_video.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", threads=4)
    
    short_output = None
    if len(short_candidates) >= 6:
        print("Building 9:16 Football YouTube Short...")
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
        s_music = create_sports_soundtrack(s_total, [])
        s_tracks = [s_music]
        if short_concat.audio is not None:
            s_tracks.insert(0, short_concat.audio)
        s_final_audio = CompositeAudioClip(s_tracks).set_duration(s_total)
        s_final_video = short_concat.set_audio(s_final_audio).set_duration(s_total)
        
        short_output = "final_football_short.mp4"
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
            "categoryId": "17"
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
    print(f"Uploaded football video successfully! Video ID: {video_id}")
    
    if thumb_path and os.path.exists(thumb_path) and video_id:
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
            ).execute()
            print("Custom football thumbnail uploaded successfully!")
        except Exception as e:
            print(f"Thumbnail upload note: {e}")
    return video_id

# التشغيل الرئيسي لوكيل كرة القدم
if __name__ == "__main__":
    with open(BIBLE_FILE, "r", encoding="utf-8") as f:
        bible = json.load(f)
        
    news = fetch_global_football_news(bible.get("recent_topics", []))
    print("Selected Football News:", news["title"])
    
    ep_num = bible["episode_count"] + 1
    script_data = generate_football_episode(news, bible)
    print(f"Total football scenes generated: {len(script_data['scenes'])}")
    
    thumb_file = create_football_thumbnail(
        script_data.get("thumbnail_hook", "TACTICAL TRAP"),
        script_data.get("featured_star", "world famous football superstar in glowing national team jersey"),
        script_data.get("thumbnail_setting", "colossal futuristic neon football stadium floating above storm clouds"),
        ep_num
    )
    time.sleep(3.5)
    
    tactical_metrics = script_data.get("tactical_metrics", {
        "Pressing Intensity": 88,
        "Transfer Radar": 92,
        "Tactical Control": 84,
        "Drama Level": 95
    })
    
    main_video, short_video, chapters_text, best_raw_img = build_football_videos(
        script_data["scenes"], ep_num, tactical_metrics
    )
    
    full_description = (
        f"PITCH PROTOCOL delivers daily global football drama, transfer radar secrets, and tactical breakdowns.\n\n"
        f"📰 BREAKING FOOTBALL NEWS (24-HOUR WIRE):\n"
        f"• Headline: {news['title']}\n"
        f"• Date Reported: {news['date']}\n"
        f"• Featured Star: {script_data.get('featured_star', 'Global Football Icons')}\n\n"
        f"📖 FULL STORY & TOPIC DETAILS:\n"
        f"{script_data.get('news_story_details', '')}\n\n"
        f"📊 TACTICAL & MERCATO INTELLIGENCE BRIEFING:\n"
        f"{script_data.get('tactical_briefing', '')}\n\n"
        f"⏱️ EPISODE CHAPTERS:\n"
        f"{chapters_text}\n\n"
        f"#Football #Soccer #TransferNews #Tactics #ChampionsLeague #WorldCup #FootballAnime #PitchProtocol"
    )
    
    # 1. رفع الحلقة الرئيسية
    main_id = upload_to_youtube(
        main_video,
        script_data["youtube_title"],
        full_description,
        ["football", "soccer", "transfer news", "tactics", "champions league", "world cup", "sports anime"],
        thumb_file
    )
    
    # 2. رفع مقطع YouTube Short بشكل آمن مع ملخص القصة ورابط الحلقة
    if short_video and main_id:
        try:
            time.sleep(5)
            main_link = "".join(["https://", "youtu.be/", main_id])
            short_title = f"{script_data.get('short_title', 'Football Tactical Intel')} | File #{ep_num:03d} #Shorts"
            short_desc = (
                f"Watch the full tactical & transfer breakdown here: {main_link}\n\n"
                f"⚽ Headline: {news['title']} ({news['date']})\n"
                f"📌 Summary: {script_data.get('episode_summary', '')}\n"
                f"#Shorts #Football #Soccer #TransferNews #Tactics #PitchProtocol"
            )
            upload_to_youtube(
                short_video,
                short_title,
                short_desc,
                ["Shorts", "football", "soccer", "transfer news", "tactics"]
            )
        except Exception as e:
            print(f"Football Short upload skipped due to daily limit: {e}")
    
    bible["episode_count"] = ep_num
    bible["recent_topics"].append(f"File #{ep_num:03d} ({news['title'][:40]}): {script_data['episode_summary']}")
    bible["recent_topics"] = bible["recent_topics"][-10:]
    
    with open(BIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(bible, f, indent=2)
