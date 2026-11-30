# Panduan Tugas Anggota Tim — Sub-Agent `sentence_translator` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`sentence_translator` (Mandarin Sentence & Translator Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/02_mandarin_sentences.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `sentences`
- **File yang BOLEH kamu edit:**
  - `backend/agents/sentence_translator/__init__.py`
  - `backend/agents/sentence_translator/tools.py`
  - `backend/agents/sentence_translator/prompts.py`
  - `backend/agents/sentence_translator/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/02_eda_sentence_translator.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `02_mandarin_sentences.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`sentences`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/sentence_translator/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom URL, link, gambar, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["category", "mandarin", "pinyin", "indonesian", "grammar_note"]
   ```
   *(Jika CSV barumu belum sempat di-update ke `SELECTED_COLUMNS`, sistem fallback tetap aman mengambil maksimal 6 kolom non-URL tanpa error).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/02_eda_sentence_translator.ipynb`:
- Sesuaikan penjelasan kategori kalimat, bahasa sumber/target di dataset CSV kamu (misal Inggris/Indonesia <-> Mandarin), dan pola tata bahasa pada `SYSTEM_PROMPT` di `backend/agents/sentence_translator/prompts.py`.
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`search_sentences` & `get_sentences_stats`) dan jujur bila data tidak ditemukan.
