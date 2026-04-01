# osint_telegram_bot.py
import telebot
import requests
import re
import asyncio
import aiohttp
from telebot import types
import os
import time
import random

# ===== YOUR BOT TOKEN HERE =====
BOT_TOKEN = "8344010103:AAFRJHcm1BfI3TEWf4emhN9_y3AE8O1YaL0"  # Replace with your token from @BotFather
bot = telebot.TeleBot(BOT_TOKEN)

# User agents for scraping
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
]

def get_session():
    """Create aiohttp session with random UA"""
    connector = aiohttp.TCPConnector(limit=5, limit_per_host=2, ttl_dns_cache=300)
    headers = {"User-Agent": random.choice(USER_AGENTS)}
    return aiohttp.ClientSession(connector=connector, headers=headers)

async def check_telegram_username(username: str) -> dict:
    """Check Telegram username via API"""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/getChat"
        params = {"chat_id": f"@{username}"}
        async with get_session() as session:
            async with session.get(url, params=params, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data['ok']:
                        user = data['result']
                        return {
                            "found": True,
                            "id": user.get('id'),
                            "first_name": user.get('first_name', ''),
                            "username": user.get('username', ''),
                            "is_bot": user.get('is_bot', False)
                        }
    except:
        pass
    return {"found": False}

async def search_phone_leaks(username: str) -> list:
    """Google dorks for phone leaks"""
    phones = []
    queries = [
        f'"{username}" ("+91" OR "91" OR "9[789]") "[0-9]{{9}}"',
        f'"{username}" ("mobile" OR "phone" OR "whatsapp")',
        f'"{username}" site:pastebin.com "{username}"'
    ]
    
    phone_pattern = r'(\+91|91|0)?[6-9]\d{9}'
    
    async with get_session() as session:
        for query in queries:
            try:
                search_url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
                async with session.get(search_url, timeout=15) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        found_phones = re.findall(phone_pattern, text, re.IGNORECASE)
                        for phone in found_phones[:3]:  # Limit
                            clean_phone = re.sub(r'[^\d]', '', phone)
                            if len(clean_phone) == 10 or len(clean_phone) == 12:
                                phones.append(clean_phone)
                        if phones:
                            break
                await asyncio.sleep(2)  # Rate limit
            except:
                continue
    
    return list(set(phones))  # Dedupe

async def check_truecaller(phone: str) -> bool:
    """Quick Truecaller check"""
    try:
        url = f"https://search5-noneu.truecaller.com/v2/search"
        params = {
            "q": phone,
            "countryCode": "in",
            "type": 4,
            "encoding": "json"
        }
        async with get_session() as session:
            async with session.get(url, params=params, timeout=10) as resp:
                return resp.status == 200
    except:
        return False

async def hunt_username(username: str) -> dict:
    """Main hunting function"""
    result = {
        "username": username,
        "phones": [],
        "sources": [],
        "confidence": 0
    }
    
    # 1. Check Telegram profile
    tg_info = await check_telegram_username(username)
    if tg_info["found"]:
        result["sources"].append("Telegram Profile")
        result["confidence"] += 30
    
    # 2. Search leaks
    phones = await search_phone_leaks(username)
    if phones:
        result["phones"] = phones
        result["sources"].append("Data Leaks")
        result["confidence"] += 50
    
    # 3. Validate phones
    valid_phones = []
    for phone in result["phones"]:
        if await check_truecaller(phone):
            valid_phones.append(phone)
            result["confidence"] += 20
    
    result["phones"] = valid_phones
    return result

# Bot Commands
@bot.message_handler(commands=['start'])
def start(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn1 = types.KeyboardButton("🔍 Hunt Username")
    markup.add(btn1)
    
    bot.send_message(
        message.chat.id,
        """🔥 Telegram Username → Mobile Hunter Bot

Just send /hunt @username

Example: /hunt @hacker

⚠️ For authorized pentesting only""",
        reply_markup=markup
    )

@bot.message_handler(commands=['hunt'])
def hunt_command(message):
    try:
        username = message.text.split()[1].strip().lstrip('@')
        if not username:
            bot.reply_to(message, "❌ Usage: /hunt @username")
            return
        
        bot.reply_to(message, f"🔎 Hunting @{username}...")
        asyncio.create_task(process_hunt(message, username))
    except IndexError:
        bot.reply_to(message, "❌ Usage: /hunt @username")

async def process_hunt(message, username: str):
    """Process hunt in background"""
    try:
        result = await hunt_username(username)
        
        if result["phones"]:
            response = f"""✅ HIT! @{username}

📱 Phones Found:
"""
            for i, phone in enumerate(result["phones"], 1):
                response += f"{i}. `{phone}`\n"
            
            response += f"\n📊 Confidence: {result['confidence']}%\n"
            response += f"🔗 Sources: {', '.join(result['sources'])}"
            
            bot.send_message(message.chat.id, response, parse_mode='Markdown')
        else:
            bot.send_message(
                message.chat.id,
                f"❌ No phones found for @{username}\n💡 Try data breach sites manually"
            )
    except Exception as e:
        bot.reply_to(message, f"⚠️ Error: {str(e)}")

@bot.message_handler(func=lambda m: True)
def handle_text(message):
    if "🔍" in message.text:
        bot.send_message(message.chat.id, "Send /hunt @username")

# Run bot
if __name__ == "__main__":
    print("🚀 Telegram OSINT Bot Started!")
    print("Press Ctrl+C to stop")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)
