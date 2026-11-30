# Panduan Tugas Anggota Tim — Sub-Agent `drama_recommender` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`drama_recommender` (Chinese Drama & Movie Recommender Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/04_chinese_dramas_movies.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `dramas`
- **File yang BOLEH kamu edit:**
  - `backend/agents/drama_recommender/__init__.py`
  - `backend/agents/drama_recommender/tools.py`
  - `backend/agents/drama_recommender/prompts.py`
  - `backend/agents/drama_recommender/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/04_eda_drama_recommender.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `04_chinese_dramas_movies.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`dramas`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/drama_recommender/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom URL poster, link, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["title", "listed_in", "release_year", "rating", "description"]
   ```
   *(Jika CSV barumu belum sempat di-update ke `SELECTED_COLUMNS`, sistem fallback tetap aman mengambil maksimal 6 kolom non-URL tanpa error).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/04_eda_drama_recommender.ipynb`:
- Sesuaikan genre dominan, rentang tahun rilis, atau kolom rating/platform di dataset aslimu pada `SYSTEM_PROMPT` di `backend/agents/drama_recommender/prompts.py`.
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`search_dramas` & `get_drama_stats`) dan tidak mengarang judul atau rating.
