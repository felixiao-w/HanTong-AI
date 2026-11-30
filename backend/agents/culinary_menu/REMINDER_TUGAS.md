# Panduan Tugas Anggota Tim — Sub-Agent `culinary_menu` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`culinary_menu` (Chinese Culinary & Menu Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/05_chinese_culinary_menu.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `culinary`
- **File yang BOLEH kamu edit:**
  - `backend/agents/culinary_menu/__init__.py`
  - `backend/agents/culinary_menu/tools.py`
  - `backend/agents/culinary_menu/prompts.py`
  - `backend/agents/culinary_menu/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/05_eda_culinary_menu.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `05_chinese_culinary_menu.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`culinary`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/culinary_menu/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom URL foto makanan, link resep, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["dish_zh", "pinyin", "region", "flavor_profile", "main_ingredients"]
   ```
   *(Jika CSV barumu belum sempat di-update ke `SELECTED_COLUMNS`, sistem fallback tetap aman mengambil maksimal 6 kolom non-URL tanpa error).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/05_eda_culinary_menu.ipynb`:
- Sesuaikan cakupan daerah masakan, profil rasa, bahan, atau catatan halal yang tersedia pada dataset aslimu di `SYSTEM_PROMPT` (`backend/agents/culinary_menu/prompts.py`).
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`search_culinary` & `get_culinary_stats`) dan jujur bila menu belum tersedia.
