# HanTong AI

**HanTong AI** (*Smart Multi-Agent Mandarin Assistant*) adalah platform pembelajaran dan eksplorasi Bahasa Mandarin berbasis **Multi-Agent Orchestration** dengan **LangGraph (`StateGraph`)**, **FastAPI**, **SQLite (`mandarin.db`) + FTS5 Precision Retrieval**, **Universal Model-Agnostic LLM Gateway**, dan **Next.js (App Router + TypeScript + Tailwind CSS)**.

Arsitektur ini dirancang modular dan tahan terhadap format dataset CSV Kaggle asli sehingga tim berisi **6 developer** dapat mengerjakan sub-agent dan notebook EDA masing-masing secara paralel tanpa konflik Git.

---

## Arsitektur Sistem (LangGraph Hybrid Supervisor + 6 Sub-Agents)

```mermaid
flowchart TD
    UI["Next.js Web Chat (frontend/src/app/page.tsx)"] -->|POST /api/v1/agent/chat| API["FastAPI Gateway (backend/main.py)"]
    API -->|"Startup lifespan: init_db()"| DB[("SQLite: backend/mandarin.db + FTS5")]
    CSV["data/*.csv (Auto-Normalize Header) atau dummy_fallback"] -->|Pandas to_sql + FTS5 sync| DB

    API --> Sup["Node: Supervisor (Hybrid Router)"]
    Sup -->|"Layer 1: Python Regex (1 bidang jelas)"| NextCheck{"Conditional Edge: route_next"}
    Sup -->|"Layer 2: LLM Structured Output RouteDecision (>1 / ambigu)"| NextCheck

    NextCheck -->|"route[0] == hsk_quiz"| A1["Sub-Agent: hsk_quiz (get_hsk_vocab / get_hsk_stats)"]
    NextCheck -->|"route[0] == sentence_translator"| A2["Sub-Agent: sentence_translator (search_sentences / get_sentences_stats)"]
    NextCheck -->|"route[0] == hanzi_stroke"| A3["Sub-Agent: hanzi_stroke (get_hanzi_strokes / get_hanzi_stats)"]
    NextCheck -->|"route[0] == drama_recommender"| A4["Sub-Agent: drama_recommender (search_dramas / get_drama_stats)"]
    NextCheck -->|"route[0] == culinary_menu"| A5["Sub-Agent: culinary_menu (search_culinary / get_culinary_stats)"]
    NextCheck -->|"route[0] == shopping_assistant"| A6["Sub-Agent: shopping_assistant (search_products / get_product_stats)"]

    A1 & A2 & A3 & A4 & A5 & A6 -->|"Precision Retrieval (FTS5 BM25 + SELECTED_COLUMNS + SQL Aggregate)"| DB
    A1 & A2 & A3 & A4 & A5 & A6 -->|"Estafet results + data_references"| NextCheck

    NextCheck -->|"route kosong"| Fin["Node: Finish (Langsung pakai jika 1 agent / Sintesis jika multi-agent)"]
    Fin -->|ChatResponse JSON| UI
```

---

## Fitur Arsitektur Utama

1. **Orkestrasi LangGraph `StateGraph` & Estafet Konteks Multi-Agent:**
   - Supervisor mengatur *workflow* berurutan (*sequential conditional routing*): setiap sub-agent selesai, hasil dan `data_references` terakumulasi ke `GraphState` (tanpa duplikasi) dan diteruskan sebagai konteks ke sub-agent berikutnya.
   - Contoh estafet: *"Rekomendasikan makanan Tiongkok pedas, lalu bedah jumlah goresan Hanzi-nya dan beri contoh kalimat memesannya"* -> `culinary_menu` menemukan `麻婆豆腐`, lalu `hanzi_stroke` menerima entitas `麻婆豆腐` dari hasil & referensi sebelumnya untuk membedah karakter `麻`, `豆`, `腐`, dan `sentence_translator` menyusun kalimat pemesanan yang relevan.
2. **Precision Retrieval Engine (`backend/core/db.py`):**
   - **Auto-Normalize Header CSV:** Header CSV Kaggle otomatis dibersihkan (lowercase, underscore, anti-duplikat/kosong) dan seluruh identifier SQL di-quote (`"col_name"`) agar aman dari keyword SQL (`order`, `group`, `rank`, `desc`).
   - **SQLite FTS5 BM25 + CJK Safeguard:** Setiap tabel utama otomatis memiliki tabel virtual FTS5 pendamping (`<table_name>_fts`). Fungsi `search_table_ranked(...)` mendukung prioritas karakter CJK (`extract_cjk_chars=True`), pencarian BM25 berperingkat dengan sanitasi sintaks FTS5, serta fallback `LIKE` terparameterisasi.
   - **Column Whitelist (`SELECTED_COLUMNS`) Tanpa Pemotongan 200 Karakter:** Setiap agent hanya mengirimkan kolom whitelist terpilih ke LLM (data sel tetap utuh tanpa dipotong di 200 karakter, hanya batas ekstrem 1500 karakter per sel untuk anomali korup). Jika `SELECTED_COLUMNS` belum cocok dengan CSV baru, sistem fallback memilih maksimal 6 kolom non-URL/ID teknis secara aman.
   - **Agregasi SQL Deterministik (`get_table_aggregate`):** Pertanyaan jumlah, distribusi kategori, atau rata-rata harga dihitung langsung di SQLite (`COUNT`, `MIN`, `MAX`, `AVG`, `GROUP BY`).
3. **Hybrid Routing Hemat Kuota API:**
   - **Layer 1 (`python_rule`):** Regex Python deterministik menangani permintaan 1 bidang tanpa panggilan LLM di tahap routing.
   - **Layer 2 (`llm_router`):** LLM Structured Output (`RouteDecision`) hanya dipanggil untuk permintaan lintas-bidang atau ambigu.
   - **Optimasi Node Finish:** Jika hanya 1 sub-agent aktif, `finish` langsung mengembalikan output sub-agent tersebut tanpa panggilan LLM tambahan.
4. **Universal LLM Gateway (`backend/core/llm_gateway.py`):**
   - Mendukung `openai`, `google_genai`, `groq`, dan `openai_compatible` (OpenRouter, Ollama, DeepSeek, dll.) via `.env` universal (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`), lengkap dengan retry/backoff untuk error `429` dan `503`.

---

## Pembagian Modul 6 Anggota Tim

Setiap folder di `backend/agents/<nama>/` memiliki file **`REMINDER_TUGAS.md`** sebagai panduan cepat 1 halaman khusus pemilik cabang tersebut.

| No | Sub-Agent (`backend/agents/`) | Peran Agent | Tool SQLite (Search + Stats) | Tabel SQLite | File CSV (`data/`) | Notebook EDA (`notebooks_visdat/`) |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `hsk_quiz` | HSK Flashcard & Quiz Agent | `get_hsk_vocab`, `get_hsk_stats` | `hsk_vocab` | `01_hsk_vocabulary.csv` | `01_eda_hsk_quiz.ipynb` |
| 2 | `sentence_translator` | Mandarin Sentence & Translator Agent | `search_sentences`, `get_sentences_stats` | `sentences` | `02_mandarin_sentences.csv` | `02_eda_sentence_translator.ipynb` |
| 3 | `hanzi_stroke` | Hanzi Stroke & Character Agent | `get_hanzi_strokes`, `get_hanzi_stats` | `hanzi_strokes` | `03_hanzi_radicals_strokes.csv` | `03_eda_hanzi_stroke.ipynb` |
| 4 | `drama_recommender` | Chinese Drama & Movie Recommender Agent | `search_dramas`, `get_drama_stats` | `dramas` | `04_chinese_dramas_movies.csv` | `04_eda_drama_recommender.ipynb` |
| 5 | `culinary_menu` | Chinese Culinary & Menu Agent | `search_culinary`, `get_culinary_stats` | `culinary` | `05_chinese_culinary_menu.csv` | `05_eda_culinary_menu.ipynb` |
| 6 | `shopping_assistant` | Mandarin Shopping Assistant Agent | `search_products`, `get_product_stats` | `products` | `06_ecommerce_products.csv` | `06_eda_shopping_assistant.ipynb` |

---

## Struktur Direktori

```text
.
├── .gitignore
├── .env.example
├── README.md
├── requirements.txt
├── data/
│   └── README.md
├── notebooks_visdat/
│   ├── 01_eda_hsk_quiz.ipynb
│   ├── 02_eda_sentence_translator.ipynb
│   ├── 03_eda_hanzi_stroke.ipynb
│   ├── 04_eda_drama_recommender.ipynb
│   ├── 05_eda_culinary_menu.ipynb
│   └── 06_eda_shopping_assistant.ipynb
├── backend/
│   ├── __init__.py
│   ├── main.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── llm_gateway.py
│   │   ├── schemas.py
│   │   └── graph.py
│   └── agents/
│       ├── __init__.py
│       ├── hsk_quiz/               # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
│       ├── sentence_translator/    # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
│       ├── hanzi_stroke/           # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
│       ├── drama_recommender/      # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
│       ├── culinary_menu/          # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
│       └── shopping_assistant/     # __init__.py, prompts.py, tools.py, agent.py, REMINDER_TUGAS.md
├── tests/
│   ├── __init__.py
│   └── test_backend.py
└── frontend/
    ├── package.json
    ├── next.config.ts
    ├── tailwind.config.ts
    ├── postcss.config.mjs
    ├── tsconfig.json
    ├── next-env.d.ts
    ├── .env.local.example
    └── src/
        └── app/
            ├── layout.tsx
            ├── globals.css
            └── page.tsx
```

---

## Cara Menjalankan Proyek

### A. Menjalankan Backend (FastAPI + LangGraph + SQLite FTS5)

1. **Buat & aktifkan virtual environment Python:**
   ```powershell
   # Windows PowerShell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   ```bash
   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies backend:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Konfigurasi `.env` universal (Model-Agnostic):**
   Salin `.env.example` menjadi `.env`, lalu isi variabel `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, dan opsional `LLM_BASE_URL` (OpenRouter / Ollama / DeepSeek).

4. **Jalankan server FastAPI dari root proyek:**
   ```bash
   uvicorn backend.main:app --reload
   ```
   Saat startup, `backend/mandarin.db` beserta 6 tabel utama & tabel FTS5 otomatis dibuat dan diisi dari `data/*.csv` (atau `dummy_fallback`).
   - Health check: `http://127.0.0.1:8000/api/v1/health`
   - Inspeksi kolom & statistik SQLite: `http://127.0.0.1:8000/api/v1/db/stats`
   - Swagger UI: `http://127.0.0.1:8000/docs`

### B. Menjalankan Pengujian Backend

```bash
python -m unittest discover -s tests -v
```

### C. Menjalankan Frontend (Next.js App Router)

1. Masuk ke folder `frontend/` dan salin environment variable:
   ```bash
   cd frontend
   cp .env.local.example .env.local
   ```
2. Install package dan jalankan server pengembangan:
   ```bash
   npm install
   npm run dev
   ```
3. Buka `http://localhost:3000` di browser.
   - **Akun Demo Bawaan (Auto-Seed saat Startup):** Anda dapat langsung masuk di `/login` menggunakan akun demo otomatis tanpa daftar ulang:
     - **Email:** `demo@hantong.ai`
     - **Password:** `hantong123`

---

## Spesifikasi Endpoint API

### 1. `POST /api/v1/agent/chat`
**Request:**
```json
{
  "session_id": "demo-session-1",
  "message": "Rekomendasikan makanan pedas khas Sichuan, bedah goresan Hanzi-nya, lalu beri contoh kalimat cara memesannya!",
  "history": []
}
```
**Response:**
```json
{
  "response": "...",
  "agents_used": ["culinary_menu", "hanzi_stroke", "sentence_translator"],
  "routing_mode": "llm_router",
  "data_references": [...]
}
```

### 2. `GET /api/v1/health`
Mengembalikan status server FastAPI (`service: "HanTong AI"`, `subtitle: "Smart Multi-Agent Mandarin Assistant"`), `llm.provider`, `llm.model`, status konfigurasi API key, serta status koneksi SQLite.

### 3. `GET /api/v1/db/stats`
Mengembalikan `row_count`, `source` (`"csv"` atau `"dummy_fallback"`), dan `columns` (daftar kolom aktual ternormalisasi) untuk 6 tabel: `hsk_vocab`, `sentences`, `hanzi_strokes`, `dramas`, `culinary`, dan `products`.

---

## Aturan Git Workflow (Tim 6 Orang Tanpa Konflik)

1. Buat branch terpisah per modul: `git checkout -b feat/<nama-agent>`.
2. Setiap anggota cukup membaca `backend/agents/<nama_agent>/REMINDER_TUGAS.md` dan **hanya mengubah**:
   - `backend/agents/<nama_agent>/` (`__init__.py`, `prompts.py`, `tools.py`, `agent.py`)
   - `notebooks_visdat/0X_eda_<nama_agent>.ipynb`
3. Anggota cukup menaruh file CSV Kaggle di `data/` lalu mengisi `SELECTED_COLUMNS` di `tools.py` sesuai output `/api/v1/db/stats` — **tanpa perlu rename kolom CSV atau notebook**.
4. Pertahankan signature fungsi `run(message: str, history=None, context=None) -> Dict[str, Any]` di `agent.py`.
5. Jangan ubah file bersama (`backend/main.py`, `backend/core/*`, `frontend/*`) tanpa koordinasi Pull Request tim.
6. Jangan commit `.env`, `.env.local`, `backend/mandarin.db`, `data/*.csv`, `node_modules/`, atau `.next/`.
