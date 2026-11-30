# Panduan Tugas Anggota Tim — Sub-Agent `shopping_assistant` (HanTong AI)

Dokumen ini adalah panduan ringkas khusus pemilik modul **`shopping_assistant` (Mandarin Shopping Assistant Agent)** agar kamu bisa bekerja paralel tanpa konflik Git.

---

## 1. File Dataset & Ruang Lingkup Edit Kamu

- **Taruh file CSV Kaggle kamu di:** `data/06_ecommerce_products.csv`
- **Nama tabel otomatis di SQLite (`backend/mandarin.db`):** `products`
- **File yang BOLEH kamu edit:**
  - `backend/agents/shopping_assistant/__init__.py`
  - `backend/agents/shopping_assistant/tools.py`
  - `backend/agents/shopping_assistant/prompts.py`
  - `backend/agents/shopping_assistant/agent.py` (pertahankan signature fungsi `run(message, history=None, context=None)`)
  - `notebooks_visdat/06_eda_shopping_assistant.ipynb`
- **Jangan ubah:** `backend/main.py`, `backend/core/*`, `frontend/*`, atau folder sub-agent milik anggota lain.

---

## 2. Checklist 3 Langkah Mengganti `SELECTED_COLUMNS` di `tools.py`

Kamu **TIDAK PERLU** me-rename kolom di file CSV Kaggle atau di Jupyter Notebook kamu! Header CSV otomatis dinormalisasi (huruf kecil + underscore) saat backend startup.

1. **Drop CSV & Jalankan Backend:**
   Taruh `06_ecommerce_products.csv` di folder `data/`, lalu jalankan:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. **Cek Nama Kolom Aktual via Endpoint Stats:**
   Buka di browser: `http://127.0.0.1:8000/api/v1/db/stats`
   Catat daftar `columns` milik tabel **`products`** (pastikan `source` sudah bernilai `"csv"`).
3. **Update `SELECTED_COLUMNS` di `backend/agents/shopping_assistant/tools.py`:**
   Pilih **4–6 nama kolom terpenting** dari daftar `columns` tersebut (abaikan kolom `img_url`, `product_link`, atau ID acak).
   ```python
   SELECTED_COLUMNS = ["product_name", "category", "price_cny", "rating", "key_specs_id"]
   ```
   *(Jika CSV barumu belum sempat di-update ke `SELECTED_COLUMNS`, sistem fallback tetap aman mengambil maksimal 6 kolom non-URL tanpa error).*

---

## 3. Menyesuaikan `prompts.py` Sesuai Hasil EDA

Setelah mengeksplorasi `notebooks_visdat/06_eda_shopping_assistant.ipynb`:
- Sesuaikan mata uang harga (CNY/IDR/USD), kategori produk, serta kolom rating/ulasan sesuai dataset Kaggle kamu di `SYSTEM_PROMPT` (`backend/agents/shopping_assistant/prompts.py`).
- **Pertahankan aturan Strict Grounding:** jangan hapus instruksi agar LLM hanya memakai hasil tool SQLite (`search_products` & `get_product_stats`) dan dilarang mengarang harga produk.
