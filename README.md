# Voxa — Real-Time Voice-Driven Screen-Aware Desktop Assistant

> An ambient AI assistant that listens, sees your screen, and speaks back — all in real time.

## Architecture

```
┌─────────────────────────────────┐
│       Tauri v2 Desktop App      │
│  ┌─────────┐  ┌──────────────┐  │
│  │ Mic/Audio│  │ Screen Capture│  │
│  └────┬─────┘  └──────┬───────┘  │
│       │    WebSocket   │         │
└───────┼────────────────┼─────────┘
        │                │
┌───────▼────────────────▼─────────┐
│     Python FastAPI Backend       │
│  ┌──────┐ ┌─────┐ ┌──────┐      │
│  │ STT  │→│ LLM │→│ TTS  │      │
│  │Deepgm│ │Gemin│ │Google│      │
│  └──────┘ └─────┘ └──────┘      │
│  ┌──────────────────────┐        │
│  │   Memory (SQLite)    │        │
│  └──────────────────────┘        │
└──────────────────────────────────┘
```

## Prerequisites

- **Rust** — `rustup` with stable-msvc toolchain
- **Node.js** — v18+
- **Python** — 3.11+
- **API Keys:**
  - [Deepgram](https://console.deepgram.com/) — Speech-to-Text
  - [Google AI Studio](https://aistudio.google.com/) — Gemini API key
  - [Google Cloud](https://console.cloud.google.com/) — TTS (service account)

## Quick Start

### 1. Clone & Install

```bash
cd voxa

# Frontend deps
npm install

# Backend deps
cd backend
python -m venv venv
# Windows:
.\venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure API Keys

```bash
cd backend
cp .env.example .env
# Edit .env with your API keys
```

### 3. Start the Backend

```bash
cd backend
.\venv\Scripts\activate   # or source venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload
```

### 4. Start the Desktop App

```bash
# From project root
npm run tauri dev
```

### 5. Use Voxa

- Click the **microphone button** or press `Ctrl+Shift+V` to start/stop listening
- Click the **screen icon** to capture your screen
- Type in the text box for text-based queries
- Voxa will respond with both text and voice

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Desktop Shell | Tauri v2 (Rust + WebView) |
| Frontend | TypeScript + Vite |
| Backend | Python + FastAPI |
| STT | Deepgram (streaming) |
| LLM | Gemini 2.0 Flash (multimodal) |
| TTS | Google Cloud TTS |
| Memory | SQLite |

## Project Structure

```
voxa/
├── src/                 # Frontend (TypeScript)
│   ├── main.ts          # App entry, WebSocket, mic, playback
│   └── styles/main.css  # Design system
├── src-tauri/           # Tauri (Rust)
│   └── src/lib.rs       # Screen capture, shortcuts
├── backend/             # Python FastAPI
│   └── app/
│       ├── main.py      # WebSocket orchestrator
│       ├── config.py    # Settings
│       ├── services/    # STT, LLM, TTS, Memory
│       ├── models/      # Data models
│       └── utils/       # Audio helpers
└── package.json
```

## License

MIT
