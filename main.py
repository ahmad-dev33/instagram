import os
import sqlite3
import time
import random
import logging
from dotenv import load_dotenv
from huggingface_hub import InferenceApi
from moviepy.editor import *
from gtts import gTTS
from PIL import Image
import numpy as np
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.chrome.options import Options
from tenacity import retry, stop_after_attempt, wait_exponential

# تهيئة الإعدادات
load_dotenv()
logging.basicConfig(
    filename='bot.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# 1. إدارة المواقع
def init_db():
    conn = sqlite3.connect('websites.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS published 
                 (url TEXT PRIMARY KEY, publish_date TEXT)''')
    conn.commit()
    conn.close()

def is_published(url):
    conn = sqlite3.connect('websites.db')
    c = conn.cursor()
    c.execute("SELECT url FROM published WHERE url=?", (url,))
    result = c.fetchone()
    conn.close()
    return result is not None

def mark_as_published(url):
    conn = sqlite3.connect('websites.db')
    c = conn.cursor()
    c.execute("INSERT INTO published VALUES (?, datetime('now'))", (url,))
    conn.commit()
    conn.close()

# 2. إنشاء المحتوى
def get_websites():
    with open("websites.txt", "r") as f:
        return [url.strip() for url in f.readlines() if url.strip()]

def generate_description(website):
    inference = InferenceApi(repo_id="facebook/bart-large-cnn", token=os.getenv("HF_API_KEY"))
    prompt = f"صِف بجملة واحدة موقع {website} ولماذا هو مفيد للمستخدمين العرب."
    result = inference(prompt)
    return result[0]['generated_text']

# 3. إنشاء الفيديو
def create_background():
    color = tuple(np.random.randint(0, 255, 3))
    img = Image.new('RGB', (1080, 1920), color)
    img.save("templates/background.png")

def create_video(website, description):
    # إنشاء الصوت
    tts = gTTS(text=description, lang='ar', slow=False)
    tts.save("outputs/voice.mp3")
    
    # إنشاء الفيديو
    create_background()
    audio = AudioFileClip("outputs/voice.mp3")
    clip = ImageClip("templates/background.png").set_duration(audio.duration)
    
    # إضافة النصوص
    text_clip = TextClip(description, fontsize=40, color='white', 
                        font="Arial", stroke_color='black', stroke_width=1,
                        size=(1000, None), method='caption').set_position('center')
    
    ad_clip = TextClip("زوروا موقعي: http://mastertalon.gamer.gd", fontsize=30, 
                      color='yellow', font="Arial-Bold").set_position(('center', 'bottom'))
    
    final_clip = CompositeVideoClip([clip, text_clip, ad_clip]).set_audio(audio)
    final_clip.write_videofile(f"outputs/{website.replace('https://', '').replace('/', '_')}.mp4", 
                              fps=24, codec='libx264', audio_codec='aac')

# 4. النشر على إنستغرام
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
def post_to_instagram(video_path):
    options = Options()
    options.add_argument("--disable-notifications")
    driver = webdriver.Chrome(options=options)
    
    try:
        driver.get("https://www.instagram.com/accounts/login/")
        time.sleep(random.uniform(2, 4))
        
        # تسجيل الدخول
        username = driver.find_element(By.NAME, "username")
        ActionChains(driver).move_to_element(username).click().send_keys(os.getenv("INSTA_USER")).perform()
        
        password = driver.find_element(By.NAME, "password")
        ActionChains(driver).move_to_element(password).click().send_keys(os.getenv("INSTA_PASS")).perform()
        
        login_button = driver.find_element(By.XPATH, "//button[@type='submit']")
        human_like_click(driver, login_button)
        time.sleep(random.uniform(5, 8))
        
        # النشر
        driver.get("https://www.instagram.com/create")
        time.sleep(random.uniform(3, 6))
        
        upload = driver.find_element(By.XPATH, "//input[@type='file']")
        upload.send_keys(os.path.abspath(video_path))
        time.sleep(random.uniform(10, 15))
        
        caption = driver.find_element(By.XPATH, "//div[@role='textbox']")
        caption.send_keys(f"موقع مفيد لك!\n{description}\n#مواقع_مفيدة #تكنولوجيا")
        
        share_button = driver.find_element(By.XPATH, "//div[text()='Share']")
        human_like_click(driver, share_button)
        time.sleep(10)
        
    finally:
        driver.quit()

def human_like_click(driver, element):
    actions = ActionChains(driver)
    actions.move_to_element(element).pause(random.uniform(0.5, 1.5)).click().perform()

# 5. الدالة الرئيسية
def main():
    init_db()
    websites = get_websites()
    
    for website in websites:
        try:
            if is_published(website):
                continue
                
            description = generate_description(website)
            create_video(website, description)
            post_to_instagram(f"outputs/{website.replace('https://', '').replace('/', '_')}.mp4")
            mark_as_published(website)
            logging.info(f"تم النشر بنجاح: {website}")
            time.sleep(6 * 60 * 60)  # انتظار 6 ساعات
            
        except Exception as e:
            logging.error(f"فشل النشر لـ {website}: {str(e)}")
            if os.getenv("TELEGRAM_BOT_TOKEN"):
                send_telegram_alert(f"⚠️ خطأ في البوت: {str(e)}")

if __name__ == "__main__":
    main()
