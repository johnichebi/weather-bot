# Weather Bot

A Telegram weather bot that gives users daily weather updates based on their location.

It uses Open-Meteo for weather data and Groq to turn the forecast data into a short, readable weather briefing.

## Features

- Get weather forecasts through Telegram
- Use your location to get local weather information
- Daily weather summaries
- Morning, afternoon, and evening breakdowns
- Rain and temperature analysis
- Weather advice based on the forecast
- Subscribe to receive weather updates

## Setup

Clone the repository:

```bash
git clone https://github.com/yourusername/weather-bot.git
cd weather-bot
````

Install the dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file:

```env
TELEGRAM_TOKEN=your_telegram_bot_token
GROQ_API_KEY=your_groq_api_key
```

Then start the bot:

```bash
python bot.py
```

## How it works

The bot gets weather data from Open-Meteo using the user's location. The forecast is then analyzed and turned into a simple weather briefing using Groq.

Users can also subscribe to receive weather updates for their saved location.

## Built With

* Python
* python-telegram-bot
* Open-Meteo API
* Groq API
* Requests

## Notes

API keys and other private information should be stored in environment variables and should never be committed to the repository.

This is a personal project built to experiment with Telegram bots, APIs, weather data, and AI-powered data analysis.
