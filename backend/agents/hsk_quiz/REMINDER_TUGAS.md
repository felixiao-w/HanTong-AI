# Panduan Tugas Anggota Tim — Sub-Agent `hsk_quiz` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`hsk_quiz` (HSK Flashcard & Quiz Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/01_hsk_vocabulary.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `hsk_vocab`
- **File yang BOLEH kamu edit:**
  - `backend/agents/hsk_quiz/__init__.py`
  - `backend/agents/hsk_quiz/tools.py`
  - `backend/agents/hsk_quiz/prompts.py`
  - `backend/agents/hsk_quiz/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/01_eda_hsk_quiz.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `01_hsk_vocabulary.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`hsk_vocab`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/hsk_quiz/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom URL, link, gambar, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["hsk_level", "hanzi", "pinyin", "meaning_id", "example_sentence"]
   ```
   *(Jika CSV barumu belum sempat di-update ke `SELECTED_COLUMNS`, sistem fallback tetap aman mengambil maksimal 6 kolom non-URL tanpa error).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/01_eda_hsk_quiz.ipynb`:
- Sesuaikan gaya kuis/flashcard, contoh level HSK yang tersedia di dataset aslimu, atau catatan kolom tambahan pada `SYSTEM_PROMPT` di `backend/agents/hsk_quiz/prompts.py`.
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`get_hsk_vocab` & `get_hsk_stats`) dan jujur bila data tidak ditemukan.
