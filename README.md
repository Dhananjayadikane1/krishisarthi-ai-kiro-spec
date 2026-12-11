# KrishiSarthi AI

A farm assistant for small farmers in **English and all 22 official Indian languages** (Eighth Schedule). It runs as a mobile-first web app. Requirements are in [requirements.md](requirements.md).

| Feature | How it works |
|---|---|
| 🤖 AI agent chat | The AI **decides by itself when to fetch live data**. "Can I spray tomorrow?" makes it check the forecast; "Onion price today?" makes it check mandi prices. It then answers from the real numbers, and each step shows as a badge (e.g. `🌦️ ✓ Nashik`). General questions are answered directly. Safety rules apply to every answer, and there are quick-question chips and voice input. |
| 🍃 Crop Doctor | The phone compresses the photo to ≤1024px JPEG, then the vision LLM returns the problem, a confidence score, safe next steps and an "ask an expert" flag. |
| 🌦️ Weather and irrigation | Open-Meteo 7-day forecast (free, no key). The LLM turns the forecast and the farmer's crop into a weekly plan: when to irrigate, when not to spray, and heat or cold risk. |
| 💰 Mandi prices | Today's prices from the data.gov.in Agmarknet API. The LLM explains them, including the best market, the seasonal trend, and whether to sell now or wait. |
| 🌱 AI season plan | The LLM writes a full plan from crop, land, soil, water and location: suitability, varieties, a stage-by-stage calendar, nutrients, irrigation, pests, cost and yield, and government schemes. |
| 🔊 Read aloud | Every AI answer can be read aloud, for farmers who find reading hard. |
| 🌐 23 languages | Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, Urdu, and English. The AI answers in the chosen language and script. Screen text for each language was translated by the AI once and saved in `ui_cache/`. Urdu, Kashmiri and Sindhi display right-to-left. A link like `/?lang=ta` opens the app in that language. |

Privacy: there are no accounts or database, and chat history stays in the browser.

## AI model

All AI runs on a free-tier LLM, by default **Google Gemini (`gemini-3.5-flash-lite`)**. It's multilingual and can read images, so it also powers the Crop Doctor. In testing, the first words appeared in **under 1 second** and full answers took **about 1.5 seconds**.

The app works with any OpenAI-compatible API, so you can switch provider by editing `.env`, with no code change:

| Provider | Cost | Notes |
|---|---|---|
| **Google Gemini** (default) | Free tier | Fast, strong in Hindi and Marathi, reads images |
| Groq | Free tier | Very fast replies |
| Hugging Face | Pre-paid credits or PRO | Open models (Gemma, Llama, Qwen) |
| Ollama | Free, offline | Runs on your own PC; slow without a GPU |

The settings for each one are in [.env.example](.env.example).

## Run

```bash
# 1. Get a free Gemini key: https://aistudio.google.com/apikey -> Create API key
copy .env.example .env        # paste the key after LLM_API_KEY=
# 2. Start the app
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://localhost:8000. To test from a phone on the same Wi-Fi, run `uvicorn app:app --host 0.0.0.0` and open `http://<your-PC-IP>:8000`.

## Structure

- `app.py`: the FastAPI backend (`/api/chat`, `/api/diagnose`, `/api/weather`, `/api/mandi`, `/api/plan`)
- `requirements.md`, `design.md`, `tasks.md`: the project spec (what the app must do, how it's built, and task progress)
- `index.html`: the whole frontend, written in vanilla JS with no build step
