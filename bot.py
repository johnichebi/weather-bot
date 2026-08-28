import os
import logging
from openai import OpenAI
from groq import Groq
import requests
import datetime
import json
import pytz 
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)
from telegram.request import HTTPXRequest
from telegram.error import TimedOut

LOCAL_TZ = pytz.timezone("Africa/Lagos")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY=os.environ.get("GROQ_API_KEY")
SUBSCRIBERS_FILE = "subscribers.json"

def load_subscribers():
    if not os.path.exists(SUBSCRIBERS_FILE):
        return []
    with open(SUBSCRIBERS_FILE, "r") as f:
        return json.load(f)
        
def save_subscribers(subs):
    with open(SUBSCRIBERS_FILE, "w") as f:
        json.dump(subs, f)

def get_user(chat_id):
    subs = load_subscribers()
    for user in subs:
        if user["chat_id"] == chat_id:
            return user
    return None

def add_subscriber(chat_id, latitude, longitude, city="Unknown"):
    subs = load_subscribers()
    subs = [u for u in subs if u["chat_id"] != chat_id]
    subs.append({
        "chat_id": chat_id,
        "latitude": latitude,
        "longitude": longitude,
        "city": city
        })
    save_subscribers(subs)
    return True

def remove_subscriber(chat_id):
    subs = load_subscribers()
    original_len = len(subs)
    subs = [u for u in subs if u["chat_id"] != chat_id]
    save_subscribers(subs)
    return len(subs) < original_len

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=GROQ_API_KEY
)
# client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def build_weather_url(latitude=7.304842, longitude=5.132314):
    return f"https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}&hourly=temperature_2m,weather_code,precipitation&timezone=auto&past_days=0&forecast_days=1"

def get_weather(latitude, longitude):
    URL = build_weather_url(latitude,longitude)
    response = requests.get(URL)
    return response.json()

# data = get_weather()

def analyze_data(data, city_name):
    prompt= f"""You are a professional meteorologist and weather communicator. Analyze the following Open-Meteo forecast data and deliver a short, concise, daily weather briefing.

    ### LOCATION CONTEXT
    - Location: {city_name}
    - Coordinates: {data['latitude']}°N, {data['longitude']}°E
    - Timezone: {data['timezone']} ({data['timezone_abbreviation']})
    - Elevation: {data['elevation']}m

    ### RAW FORECAST DATA
    {json.dumps(data['hourly'], indent=2)}

    ### YOUR TASK
    1. **Decode WMO Weather Codes** using this standard:
    - 0: Clear sky
    - 1/2: Mainly/Partly cloudy
    - 3: Overcast
    - 45/48: Foggy
    - 51-55: Drizzle
    - 61-65: Rain
    - 71-77: Snow
    - 80-82: Rain showers (slight/moderate/violent)
    - 85-86: Snow showers
    - 95-99: Thunderstorm

    2. **Analyze Temperature Trends**: Identify the coldest and warmest periods, and describe the daily temperature curve.

    3. **Analyze Precipitation**: Note when rain is expected, intensity (light/moderate/heavy based on mm), and duration.

    4. **Synthesize a Daily Summary** (3-4 sentences max) covering:
    - Morning conditions
    - Afternoon conditions  
    - Evening conditions
    - Any weather warnings or advisories (Not compulsory)

    5. **Give Practical Advice**: Carry an umbrella? Best time for outdoor activities?...

    ### OUTPUT FORMAT
    Return ONLY a JSON object with this exact structure:
    {{
    "summary": "Brief human-readable overview",
    "morning": "6am-12pm conditions",
    "afternoon": "12pm-6pm conditions", 
    "evening": "6pm-midnight conditions",
    "temp_high": "XX°C at HH:MM",
    "temp_low": "XX°C at HH:MM",
    "precipitation": "Description of expected rain",
    "advisory": "Practical advice for the day",
    "alert": "null or specific warning if conditions are severe"
    }}

    Rules:
    - Use 24-hour time format (HH:MM)
    - Be specific about timing (e.g., "rain expected between 16:00 and 18:00")
    - Keep the summary conversational but precise
    - If precipitation is 0mm, explicitly state "No rain expected"
    - Do NOT wrap the JSON in markdown code fences or backticks
    - Return raw JSON only, starting with {{ and ending with }} 

    """
    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[{"role":"user", 'content':prompt}],
        temperature=0.3
    )
    return response.choices[0].message.content

# summary = analyze_data()

def format_message(ai_response, city, lat, lon):
    try:
        clean = ai_response.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1] 
            if clean.startswith("json"):
                clean = clean[4:]  
        data = json.loads(ai_response)
        return (
            f"🌤️ *Daily Weather Briefing*\n\n"
            f"📍 *{city}* ({lat:.4f}°N, {lon:.4f}°E)\n\n"
            f"*{data['summary']}*\n\n"
            f"🌅 *Morning:* {data['morning']}\n"
            f"☀️ *Afternoon:* {data['afternoon']}\n"
            f"🌙 *Evening:* {data['evening']}\n\n"
            f"🌡️ High: {data['temp_high']}\n"
            f"🧊 Low: {data['temp_low']}\n"
            f"🌧️ Precipitation: {data['precipitation']}\n\n"
            f"💡 *Advice:* {data['advisory']}\n"
        )
    except:
        return f"🌤️ Weather for {city}:\n\n{ai_response}"

#--------------------telegram------------------------#
ASKING_LOCATION = 1

async def start_command(update: Update, context:ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    exists = get_user(chat_id)
    if exists:
        await update.message.reply_text(
            f"You are already subscribed for *{exists['city']}*\n\n"
            f"📍 {exists['latitude']}, {exists['longitude']}\n\n"
            "/stop to unsubscribe.\n"
            # "/start to update location.\n"
            "/weather to get forecast now.",
            parse_mode="Markdown"
        )
        return ConversationHandler.END

    location_button = KeyboardButton(
        text="📍 Share My Location",
        request_location=True
    )
    keyboard = ReplyKeyboardMarkup(
        [[location_button]],
        one_time_keyboard=True,
        resize_keyboard=True
    )
    await update.message.reply_text(
        "Welcome! \n\n"
        "Your location is needed to send accurate weather forecasts. \n"
        "Tap the button below to share your coordinates.\n",
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    return ASKING_LOCATION

async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    removed = remove_subscriber(chat_id)
    msg = "✅ Unsubscribed successfully." if removed else "You weren't subscribed."
    await update.message.reply_text(msg)

async def location_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    location = update.message.location
    latitude = location.latitude
    longitude = location.longitude
    city = "Your location"
    add_subscriber(chat_id,latitude,longitude,city)

    await update.message.reply_text(
        f"✅ Subscribed! \n"
        f"📍 Location: {latitude}, {longitude}\n"
        f"🕖 You will recieve daily weather at 7:00 AM\n\n"
        f"Send /stop to unsubscribe\n"
        f"Send /weather to get forecast now.",
        reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END
async def coordinates_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text = update.message.text
    try:
        parts = [p.strip() for p in text.split(",")]
        latitude = float(parts[0])
        longitude = float(parts[1])
        city = parts[2] if len(parts) > 2 else "Unknown"
        
        add_subscriber(chat_id, latitude, longitude, city)
        
        await update.message.reply_text(
            f"✅ Subscribed for *{city}*!\n"
            f"📍 {latitude}, {longitude}\n"
            f"🕖 Daily weather at 7:00 AM.",
            parse_mode="Markdown"
        )
        return ConversationHandler.END
        
    except (ValueError, IndexError):
        await update.message.reply_text(
            "❌ Invalid format. Please send like:\n"
            "`7.304842, 5.132314, Akure`\n"
            "Or tap the location button.",
            parse_mode="Markdown"
        )
        return ASKING_LOCATION

async def send_daily_weather(context: ContextTypes.DEFAULT_TYPE):
    subscribers = load_subscribers()
    failed = []

    for user in subscribers:
        chat_id = user["chat_id"]
        lat = user["latitude"]
        lon = user["longitude"]
        city = user.get("city", "Your Location")
        
        try:
            data = get_weather(lat, lon)
            
            ai_summary = analyze_data(data, city)
            message = format_message(ai_summary, city, lat, lon)
            
            await context.bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode="Markdown"
            )
            
        except Exception as e:
            logging.error(f"Failed for {chat_id}: {e}")
            failed.append(chat_id)
    
    if failed:
        subs = load_subscribers()
        subs = [u for u in subs if u["chat_id"] not in failed]
        save_subscribers(subs)

async def weather_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = get_user(chat_id)
    
    if not user:
        await update.message.reply_text(
            "❌ You're not subscribed yet.\n"
            "Send /start to set up your location first."
        )
        return
    
    lat = user["latitude"]
    lon = user["longitude"]
    city = user.get("city", "Your Location")
    
    loading_msg = await update.message.reply_text("⏳ Fetching your weather forecast...")
    
    try:
        data = get_weather(lat, lon)
        ai_summary = analyze_data(data, city)
        message = format_message(ai_summary, city, lat, lon)
        
        await loading_msg.edit_text(message, parse_mode="Markdown")
        
    except Exception as e:
        logging.error(f"Weather command failed for {chat_id}: {e}")
        await loading_msg.edit_text(
            "❌ Could not fetch weather right now. Please try again later."
        )

def main():
    request_config = HTTPXRequest(connect_timeout=20, read_timeout=20)
    application = Application.builder().token(TELEGRAM_TOKEN).request(request_config).build()
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start_command)],
        states={
            ASKING_LOCATION: [
                MessageHandler(filters.LOCATION, location_received),
                MessageHandler(filters.TEXT & ~filters.COMMAND, coordinates_text)
            ]
        },
        fallbacks=[CommandHandler("stop", stop_command)]
    )
    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("stop", stop_command))
    application.add_handler(CommandHandler("weather", weather_command)) 
    application.job_queue.run_daily(
        callback=send_daily_weather,
        time=datetime.time(hour=7, minute=0, tzinfo=LOCAL_TZ),
        name="daily_weather"
    )
    
    print("Bot running...")
    try:
        application.run_polling()
    except TimedOut:
        print("TimeOut Error")

if __name__ == "__main__":
    main()
