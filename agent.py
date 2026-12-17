import os
import json
import time
import asyncio
import random
import urllib.parse
from PIL import Image

# إصلاح توافق مكتبة Pillow الحديثة مع MoviePy
if not hasattr(Image, 'ANTIALIAS'):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

import feedparser
import requests
import edge_tts
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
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

# 3. توليد السيناريو والمشاهد عبر Gemini مع التبديل التلقائي للنماذج عند الضغط
def generate_episode_script(news, bible):
    ep_num = bible["episode_count"] + 1
    prompt = f"""
    You are the lead writer for an anime conspiracy series called "{bible['series_title']}".
    
    STORY BIBLE & SYNDICATES:
    {json.dumps(bible['syndicates'], indent=2)}
    
    CURRENT WAR STATUS:
    {json.dumps(bible['war_status'])}
    
    RECENT EVENTS SUMMARY:
    {bible['recent_episodes_summary'][-5:]}
    
    TODAY'S REAL-WORLD NEWS (Past 24h):
    Title: {news['title']}
    Details: {news['summary']}
    
    TASK:
    Write Episode #{ep_num}. Weave today's real-world disaster into the ongoing shadow war between the 5 syndicates. Show which syndicate staged or triggered it, and which rival syndicate tried to sabotage it.
    
    REQUIREMENTS:
    1. Total narration MUST be between 800 and 950 words so the video lasts 5 to 6 minutes.
    2. Break the episode into exactly 55 scenes.
    3. For each scene, provide:
       - "narration": Engaging, dramatic English narration by The Archivist (14-18 words per scene).
       - "image_prompt": Detailed anime scene description in English. Always incorporate this visual style: "{bible['visual_style']}". Do NOT include text/words inside the image.
    4. Provide a catchy YouTube title, description (include a clear fiction disclaimer at the top), an updated 1-sentence summary of this episode, and updated war_status percentages.
    
    OUTPUT STRICTLY AS VALID JSON:
    {{
      "youtube_title": "Episode {ep_num}: ...",
      "youtube_description": "Disclaimer: This video is a fictional sci-fi conspiracy drama inspired by recent global news...\\n\\n...",
      "episode_summary": "...",
      "updated_war_status": {{...}},
      "scenes": [
        {{"narration": "...", "image_prompt": "..."}},
        ...
      ]
    }}
    """
    
    models_to_try = [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-3.5-flash-lite",
        "gemini-2.0-flash"
    ]
    
    for model_name in models_to_try:
        for attempt in range(2):
            try:
                print(f"Trying model: {model_name} (attempt {attempt+1})...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                )
                return json.loads(response.text)
            except Exception as e:
                print(f"Model {model_name} failed: {e}")
                time.sleep(10)
                
    raise RuntimeError("All Gemini models are currently unavailable due to high demand.")

# 4. توليد الصوت المجاني عبر Edge-TTS
async def generate_voice(text, output_path):
    communicate = edge_tts.Communicate(text, "en-US-ChristopherNeural", rate="-5%")
    await communicate.save(output_path)

# 5. توليد صور الأنمي مجاناً عبر Pollinations.ai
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
            time.sleep(5)
    return False

# 6. المونتاج وتطبيق حركة الكاميرا
def build_video(scenes):
    clips = []
    for idx, scene in enumerate(scenes):
        print(f"Processing scene {idx+1}/{len(scenes)}...")
        audio_path = os.path.join(TEMP_DIR, f"audio_{idx}.mp3")
        img_path = os.path.join(TEMP_DIR, f"img_{idx}.jpg")
        
        asyncio.run(generate_voice(scene["narration"], audio_path))
        success = generate_anime_image(scene["image_prompt"], img_path)
        
        if not success or not os.path.exists(audio_path):
            continue
            
        audio_clip = AudioFileClip(audio_path)
        duration = audio_clip.duration + 0.2
        
        img_clip = (ImageClip(img_path)
                    .set_duration(duration)
                    .resize(lambda t: 1 + 0.04 * (t / duration))
                    .set_position("center")
                    .set_audio(audio_clip))
        clips.append(img_clip)
        time.sleep(1.5)
        
    final_video = concatenate_videoclips(clips, method="compose")
    output_video = "final_episode.mp4"
    final_video.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", threads=4)
    return output_video

# 7. الرفع التلقائي على يوتيوب
def upload_to_youtube(video_path, title, description):
    if not YOUTUBE_TOKEN_JSON:
        print("YouTube token missing. Skipping upload.")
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
    
    script_data = generate_episode_script(news, bible)
    video_file = build_video(script_data["scenes"])
    upload_to_youtube(video_file, script_data["youtube_title"], script_data["youtube_description"])
    
    # تحديث ذاكرة القصة
    bible["episode_count"] += 1
    bible["war_status"] = script_data["updated_war_status"]
    bible["recent_episodes_summary"].append(f"Ep {bible['episode_count']}: {script_data['episode_summary']}")
    bible["recent_episodes_summary"] = bible["recent_episodes_summary"][-10:]
    
    with open(BIBLE_FILE, "w", encoding="utf-8") as f:
        json.dump(bible, f, indent=2)
