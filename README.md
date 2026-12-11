# KrishiSarthi AI

A multilingual (English / हिंदी / मराठी) farm assistant for small farmers. It runs as a mobile-first web app. Requirements are in [requirements.md](requirements.md).

| Feature | How it works |
|---|---|
| 💬 Chat and crop guidance | The open LLM answers in the farmer's language and follows safety rules for pesticide advice. Includes quick-question chips and voice input. |
| 🍃 Crop Doctor | The phone compresses the photo to ≤1024px JPEG, then the vision LLM returns the problem, a confidence score, safe next steps and an "ask an expert" flag. |
| 🌦️ Weather and irrigation | Open-Meteo 7-day forecast (free, no key). The LLM turns the forecast and the farmer's crop into a weekly plan: when to irrigate, when not to spray, and heat or cold risk. |
| 💰 Mandi prices | Today's prices from the data.gov.in Agmarknet API. The LLM explains them, including the best market, the seasonal trend, and whether to sell now or wait. |
| 🌱 AI season plan | The LLM writes a full plan from crop, land, soil, water and location: suitability, varieties, a stage-by-stage calendar, nutrients, irrigation, pests, cost and yield, and government schemes. |
| 🔊 Read aloud | Every AI answer can be read aloud in English, Hindi or Marathi, for farmers who find reading hard. |

Privacy: there are no accounts or database, and chat history stays in the browser.

## AI model

All AI runs on a free, open LLM, by default **Google's Gemma 3 27B through [Hugging Face Inference Providers](https://huggingface.co/docs/inference-providers)**. Gemma 3 is multilingual and can read images, so it also powers the Crop Doctor.

The app works with any OpenAI-compatible API, so you can switch provider by editing `.env`, with no code change:

| Provider | Cost | Notes |
|---|---|---|
| **Hugging Face** (default) | Free token, small monthly credits | Open models (Gemma, Llama, Qwen) |
| Groq | Free tier | Very fast replies |
| Google Gemini | Free tier | Strong in Hindi and Marathi |
| Ollama | Free, offline | Runs on your own PC; slow without a GPU |

The settings for each one are in [.env.example](.env.example).

## Run

```bash
# 1. Get a free token: huggingface.co -> Settings -> Access Tokens
#    (Fine-grained, tick "Make calls to Inference Providers")
copy .env.example .env        # put the token in HF_TOKEN=
# 2. Start the app
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://localhost:8000. To test from a phone on the same Wi-Fi, run `uvicorn app:app --host 0.0.0.0` and open `http://<your-PC-IP>:8000`.

## Structure

- `app.py`: the FastAPI backend (`/api/chat`, `/api/diagnose`, `/api/weather`, `/api/mandi`, `/api/plan`)
- `requirements.md`, `design.md`, `tasks.md`: the project spec (what the app must do, how it's built, and task progress)
- `index.html`: the whole frontend, written in vanilla JS with no build step
