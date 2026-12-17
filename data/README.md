# Folder Dataset (`data/`) — HanTong AI

Folder ini menyimpan 7 file dataset CSV (termasuk file CSV asli dari Kaggle dan korpus terkurasi) yang diimpor otomatis ke database SQLite (`backend/mandarin.db`) oleh `backend/core/db.py` saat FastAPI startup, serta digunakan untuk analisis EDA pada folder `notebooks_visdat/`.

> **Catatan Git:** File dataset CSV final di folder ini ikut di-track di Git agar seluruh tim memiliki dataset lengkap di satu tempat. Simpan file mentah atau berukuran sangat besar di folder `raw_data/` (diabaikan oleh `.gitignore`), dan pastikan setiap file CSV di `data/` tetap di bawah batas 100 MB GitHub.

## Alur Kerja Kaggle CSV Tanpa Rename Kolom (Precision Retrieval)

1. Saat FastAPI dijalankan (`uvicorn backend.main:app --reload`), *lifespan hook* memanggil `init_db()`.
2. Untuk setiap tabel pada daftar di bawah:
   - Jika file CSV tersedia di `data/` dan tidak kosong, data dibaca via `pandas.read_csv()` lalu **seluruh nama kolom dinormalisasi otomatis** (lowercase + underscore, bebas duplikat/kosong) dan dimuat ke SQLite bersama tabel virtual **FTS5** (`<table_name>_fts`) untuk pencarian berperingkat **BM25**.
   - Jika file CSV belum ada di `data/`, `backend/core/db.py` otomatis mengisi **`dummy_fallback`** (>= 7 baris per tabel; >= 2 baris untuk `culinary_ingredients`) agar seluruh sub-agent dan endpoint API langsung siap didemokan tanpa error.
3. **Kamu TIDAK PERLU me-rename kolom di file CSV Kaggle atau Jupyter Notebook!**
   - Jalankan server backend, lalu buka `GET http://127.0.0.1:8000/api/v1/db/stats`.
   - Lihat daftar `columns` aktual untuk tabel milikmu, lalu tulis **4–6 nama kolom terpenting** tersebut ke konstanta `SELECTED_COLUMNS` di `backend/agents/<nama_agent>/tools.py` (abaikan kolom URL gambar, link, atau ID acak).
   - Jika `SELECTED_COLUMNS` belum sempat diperbarui saat CSV baru dimasukkan, sistem otomatis memilih maksimal 6 kolom non-URL/ID teknis secara aman tanpa error.

## Daftar 7 File CSV & Tabel SQLite

| No | Nama File CSV (`data/`) | Ukuran (Baris × Kolom) | Nama Tabel SQLite | Modul Sub-Agent (`backend/agents/`) | Tool Pencarian & Agregasi |
| :-: | :--- | :---: | :--- | :--- | :--- |
| 1 | `01_hsk_vocabulary.csv` | 11.000 × 10 | `hsk_vocab` | `hsk_quiz` | `get_hsk_vocab`, `get_hsk_stats` |
| 2 | `02_mandarin_sentences.csv` | 72.617 × 6 | `sentences` | `sentence_translator` | `search_sentences`, `get_sentences_stats` |
| 3 | `03_hanzi_radicals_strokes.csv` | 9.512 × 17 | `hanzi_strokes` | `hanzi_stroke` | `get_hanzi_strokes`, `get_hanzi_stats` |
| 4 | `04_chinese_dramas_movies.csv` | 2.216 × 21 | `dramas` | `drama_recommender` | `search_dramas`, `get_drama_stats` |
| 5 | `05_chinese_culinary_menu.csv` | 3.000 × 31 | `culinary` | `culinary_menu` | `search_culinary`, `get_culinary_stats` |
| 6 | `05_chinese_ingredients_info.csv` | 349 × 16 | `culinary_ingredients` | `culinary_menu` | Profil gizi, khasiat (`benefits`), `suitable_for`, & kontraindikasi (`not_suitable_for`) bahan |
| 7 | `06_ecommerce_products.csv` | 1.000 × 24 | `products` | `shopping_assistant` | `search_products`, `get_product_stats` |
