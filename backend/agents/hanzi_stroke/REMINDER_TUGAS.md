# Panduan Tugas Anggota Tim — Sub-Agent `hanzi_stroke` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`hanzi_stroke` (Hanzi Stroke & Character Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/03_hanzi_radicals_strokes.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `hanzi_strokes`
- **File yang BOLEH kamu edit:**
  - `backend/agents/hanzi_stroke/__init__.py`
  - `backend/agents/hanzi_stroke/tools.py`
  - `backend/agents/hanzi_stroke/prompts.py`
  - `backend/agents/hanzi_stroke/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/03_eda_hanzi_stroke.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `03_hanzi_radicals_strokes.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`hanzi_strokes`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/hanzi_stroke/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom URL, link, gambar, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["character", "pinyin", "radical", "stroke_count", "stroke_order", "mnemonic"]
   ```
   *(Pastikan kolom karakter Hanzi dan jumlah goresan masuk ke whitelist agar fitur `extract_cjk_chars=True` dan filter `max_strokes` bekerja optimal).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/03_eda_hanzi_stroke.ipynb`:
- Sesuaikan format pembedahan radikal, komponen dekomposisi (IDS), atau mnemonik yang tersedia di dataset aslimu pada `SYSTEM_PROMPT` di `backend/agents/hanzi_stroke/prompts.py`.
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`get_hanzi_strokes` & `get_hanzi_stats`) dan jujur bila karakter belum tersedia di database lokal.
