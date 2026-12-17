"""Manajemen SQLite (mandarin.db), auto-import CSV via Pandas, fallback dummy seed, dan query deterministik."""

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from backend.core.config import DB_PATH, get_data_path

TABLE_CSV_MAP: Dict[str, str] = {
    "hsk_vocab": "01_hsk_vocabulary.csv",
    "sentences": "02_mandarin_sentences.csv",
    "hanzi_strokes": "03_hanzi_radicals_strokes.csv",
    "dramas": "04_chinese_dramas_movies.csv",
    "culinary": "05_chinese_culinary_menu.csv",
    "culinary_ingredients": "05_chinese_ingredients_info.csv",
    "products": "06_ecommerce_products.csv",
}

_STOPWORDS = {
    "dan", "atau", "yang", "di", "ke", "dari", "untuk", "dengan", "pada", "dalam",
    "tolong", "saya", "aku", "kamu", "mau", "ingin", "bisa", "apa", "apakah",
    "bagaimana", "berikan", "buatkan", "cari", "carikan", "rekomendasikan", "jelaskan",
    "bedah", "contoh", "cara", "dong", "ya", "ini", "itu", "nya", "lalu", "kemudian",
    "the", "a", "an", "of", "in", "to", "for", "and", "or", "is", "are", "me", "please",
}

FALLBACK_DATA: Dict[str, List[Dict[str, Any]]] = {
    "hsk_vocab": [
        {
            "id": 1,
            "hsk_level": "HSK 1",
            "hanzi": "你好",
            "pinyin": "nǐ hǎo",
            "meaning_id": "Halo / Apa kabar",
            "part_of_speech": "salam",
            "example_sentence": "你好，请问菜单在哪里？",
        },
        {
            "id": 2,
            "hsk_level": "HSK 1",
            "hanzi": "谢谢",
            "pinyin": "xiè xie",
            "meaning_id": "Terima kasih",
            "part_of_speech": "ungkapan",
            "example_sentence": "谢谢你的帮助！",
        },
        {
            "id": 3,
            "hsk_level": "HSK 1",
            "hanzi": "吃",
            "pinyin": "chī",
            "meaning_id": "Makan",
            "part_of_speech": "kata kerja",
            "example_sentence": "我想吃麻婆豆腐。",
        },
        {
            "id": 4,
            "hsk_level": "HSK 1",
            "hanzi": "茶",
            "pinyin": "chá",
            "meaning_id": "Teh",
            "part_of_speech": "kata benda",
            "example_sentence": "请给我一杯热茶。",
        },
        {
            "id": 5,
            "hsk_level": "HSK 2",
            "hanzi": "便宜",
            "pinyin": "pián yi",
            "meaning_id": "Murah",
            "part_of_speech": "kata sifat",
            "example_sentence": "这件衣服很便宜。",
        },
        {
            "id": 6,
            "hsk_level": "HSK 2",
            "hanzi": "好吃",
            "pinyin": "hǎo chī",
            "meaning_id": "Enak / Lezat",
            "part_of_speech": "kata sifat",
            "example_sentence": "这家店的牛肉面很好吃。",
        },
        {
            "id": 7,
            "hsk_level": "HSK 3",
            "hanzi": "菜单",
            "pinyin": "cài dān",
            "meaning_id": "Daftar menu",
            "part_of_speech": "kata benda",
            "example_sentence": "服务员，请给我菜单。",
        },
        {
            "id": 8,
            "hsk_level": "HSK 4",
            "hanzi": "推荐",
            "pinyin": "tuī jiàn",
            "meaning_id": "Merekomendasikan",
            "part_of_speech": "kata kerja",
            "example_sentence": "你有什么推荐的菜吗？",
        },
    ],
    "sentences": [
        {
            "id": 1,
            "category": "memesan_makanan",
            "mandarin": "服务员，请给我一份麻婆豆腐，少辣。",
            "pinyin": "Fúwùyuán, qǐng gěi wǒ yí fèn Mápó Dòufu, shǎo là.",
            "indonesian": "Pelayan, tolong berikan saya satu porsi Mapo Tofu, sedikit pedas.",
            "grammar_note": "一份 (yí fèn) adalah kata bantu bilangan untuk satu porsi hidangan; 少辣 (shǎo là) berarti sedikit pedas.",
        },
        {
            "id": 2,
            "category": "memesan_makanan",
            "mandarin": "你们这里有什么特色菜推荐吗？",
            "pinyin": "Nǐmen zhèlǐ yǒu shénme tèsè cài tuījiàn ma?",
            "indonesian": "Apakah ada menu spesial yang Anda rekomendasikan di sini?",
            "grammar_note": "特色菜 (tèsè cài) berarti hidangan khas; partikel 吗 (ma) membentuk kalimat tanya ya/tidak.",
        },
        {
            "id": 3,
            "category": "memesan_makanan",
            "mandarin": "请不要放香菜，谢谢。",
            "pinyin": "Qǐng bú yào fàng xiāngcài, xièxie.",
            "indonesian": "Tolong jangan masukkan daun ketumbar, terima kasih.",
            "grammar_note": "不要放 (bú yào fàng) digunakan untuk meminta tidak menambahkan bahan tertentu.",
        },
        {
            "id": 4,
            "category": "memesan_makanan",
            "mandarin": "你好，我要点菜，这个怎么卖？",
            "pinyin": "Nǐ hǎo, wǒ yào diǎncài, zhège zěnme mài?",
            "indonesian": "Halo, saya mau memesan makanan, yang ini harganya berapa?",
            "grammar_note": "点菜 (diǎncài) berarti memesan hidangan di restoran.",
        },
        {
            "id": 5,
            "category": "belanja",
            "mandarin": "老板，这个可以便宜一点吗？",
            "pinyin": "Lǎobǎn, zhège kěyǐ piányi yìdiǎn ma?",
            "indonesian": "Bos/Penjual, apakah barang ini bisa lebih murah sedikit?",
            "grammar_note": "一点 (yìdiǎn) di belakang kata sifat bermakna 'sedikit lebih ...' untuk menawar dengan sopan.",
        },
        {
            "id": 6,
            "category": "belanja",
            "mandarin": "请问这个还有现货吗？什么时候发货？",
            "pinyin": "Qǐngwèn zhège hái yǒu xiànhuò ma? Shénme shíhou fāhuò?",
            "indonesian": "Permisi, apakah produk ini masih ready stock? Kapan dikirim?",
            "grammar_note": "现货 (xiànhuò) = stok tersedia; 发货 (fāhuò) = mengirim paket.",
        },
        {
            "id": 7,
            "category": "salam",
            "mandarin": "不好意思，请问洗手间在哪里？",
            "pinyin": "Bù hǎoyìsi, qǐngwèn xǐshǒujiān zài nǎlǐ?",
            "indonesian": "Maaf mengganggu, permisi di mana letak kamar kecil?",
            "grammar_note": "不好意思 + 请问 adalah pembuka sopan standar sebelum bertanya kepada orang lain.",
        },
        {
            "id": 8,
            "category": "harian",
            "mandarin": "请给我结账，可以用手机支付吗？",
            "pinyin": "Qǐng gěi wǒ jiézhàng, kěyǐ yòng shǒujī zhīfù ma?",
            "indonesian": "Tolong hitungkan tagihan saya, apakah bisa bayar pakai ponsel?",
            "grammar_note": "结账 (jiézhàng) berarti membayar tagihan / check out.",
        },
    ],
    "hanzi_strokes": [
        {
            "id": 1,
            "character": "麻",
            "pinyin": "má",
            "meaning_id": "Rami / Kebas (sensasi pedas Sichuan)",
            "radical": "广 / 麻",
            "radical_meaning": "Atap / Tanaman rami",
            "stroke_count": 11,
            "stroke_order": "Titik -> Horisontal -> Lengkung kiri -> komponen 林 kiri -> komponen 林 kanan",
            "components": "广 (atap) + 林 (hutan/dua pohon 木)",
            "mnemonic": "Dua pohon (林) dijemur di bawah atap (广) untuk diolah menjadi serat rami (麻).",
        },
        {
            "id": 2,
            "character": "豆",
            "pinyin": "dòu",
            "meaning_id": "Kacang / Kedelai",
            "radical": "豆",
            "radical_meaning": "Wadah berkaki / Kacang",
            "stroke_count": 7,
            "stroke_order": "Horisontal -> Vertikal -> Lipat kanan -> Horisontal -> Titik -> Lengkung kiri -> Horisontal panjang",
            "components": "Karakter tunggal piktografis wadah makanan berkaki",
            "mnemonic": "Bentuknya menyerupai mangkuk berkaki berisi biji kacang/kedelai.",
        },
        {
            "id": 3,
            "character": "腐",
            "pinyin": "fǔ",
            "meaning_id": "Fermentasi / Lunak / Tahu (dalam 豆腐)",
            "radical": "肉",
            "radical_meaning": "Daging / Organ",
            "stroke_count": 14,
            "stroke_order": "Tulis komponen luar 府 (广 + 付) -> komponen dalam 肉 (daging)",
            "components": "府 (gudang/kantor) + 肉 (daging)",
            "mnemonic": "Daging (肉) yang disimpan terlalu lama di gudang (府) menjadi lunak/terfermentasi (腐).",
        },
        {
            "id": 4,
            "character": "辣",
            "pinyin": "là",
            "meaning_id": "Pedas",
            "radical": "辛",
            "radical_meaning": "Pahit / Pedas / Kerja keras",
            "stroke_count": 14,
            "stroke_order": "Komponen kiri 辛 (7 goresan) -> komponen kanan 束 (7 goresan)",
            "components": "辛 (pedas/tajam) + 束 (ikat/ikat kayu)",
            "mnemonic": "Rasa tajam 辛 yang mengikat 束 lidah Anda menggambarkan sensasi pedas (辣).",
        },
        {
            "id": 5,
            "character": "面",
            "pinyin": "miàn",
            "meaning_id": "Mi / Tepung / Permukaan / Wajah",
            "radical": "面",
            "radical_meaning": "Wajah / Permukaan",
            "stroke_count": 9,
            "stroke_order": "Horisontal atas -> Lengkung pendek -> Vertikal kiri -> Lipat kanan -> 2 garis vertikal dalam -> 2 garis horisontal dalam -> Horisontal penutup",
            "components": "Karakter tunggal (piktografis wajah berbingkai)",
            "mnemonic": "Bingkai kotak dengan garis di dalamnya tampak seperti wajah atau semangkuk mi yang tertata.",
        },
        {
            "id": 6,
            "character": "好",
            "pinyin": "hǎo",
            "meaning_id": "Baik / Bagus",
            "radical": "女",
            "radical_meaning": "Perempuan / Ibu",
            "stroke_count": 6,
            "stroke_order": "Lengkung titik -> Lengkung kiri -> Horisontal -> Lipat kait -> Lengkung -> Horisontal",
            "components": "女 (ibu/perempuan) + 子 (anak)",
            "mnemonic": "Seorang ibu (女) bersama anaknya (子) melambangkan hal yang baik dan harmonis (好).",
        },
        {
            "id": 7,
            "character": "吃",
            "pinyin": "chī",
            "meaning_id": "Makan",
            "radical": "口",
            "radical_meaning": "Mulut",
            "stroke_count": 6,
            "stroke_order": "Komponen 口 (3 goresan) -> komponen kanan 乞 (3 goresan)",
            "components": "口 (mulut) + 乞 (memohon/nafas)",
            "mnemonic": "Mulut (口) membuka untuk menyantap makanan -> makan (吃).",
        },
        {
            "id": 8,
            "character": "茶",
            "pinyin": "chá",
            "meaning_id": "Teh",
            "radical": "艹",
            "radical_meaning": "Rumput / Tumbuhan",
            "stroke_count": 9,
            "stroke_order": "Radikal rumput 艹 (3 goresan) -> atap 人 -> batang kayu 朩",
            "components": "艹 (daun/tumbuhan) + 人 (orang) + 木 (pohon)",
            "mnemonic": "Orang (人) berteduh di antara daun (艹) dan pohon (木) sambil memetik daun teh (茶).",
        },
        {
            "id": 9,
            "character": "水",
            "pinyin": "shuǐ",
            "meaning_id": "Air",
            "radical": "水",
            "radical_meaning": "Air",
            "stroke_count": 4,
            "stroke_order": "Kait vertikal tengah -> Horisontal lengkung kiri -> Lengkung kanan pendek -> Sapuan kanan bawah",
            "components": "Karakter tunggal piktografis aliran sungai",
            "mnemonic": "Garis tengah dengan percikan kiri dan kanan persis seperti aliran air sungai (水).",
        },
        {
            "id": 10,
            "character": "学",
            "pinyin": "xué",
            "meaning_id": "Belajar",
            "radical": "子",
            "radical_meaning": "Anak / Pelajar",
            "stroke_count": 8,
            "stroke_order": "Tiga titik atas -> Atap 冖 -> Komponen 子 (3 goresan)",
            "components": "⺍ (tiga titik) + 冖 (atap) + 子 (anak)",
            "mnemonic": "Seorang anak (子) tekun belajar di bawah atap sekolah (冖).",
        },
    ],
    "dramas": [
        {
            "id": 1,
            "title_zh": "偷偷藏不住",
            "pinyin": "Tōutōu Cáng Bú Zhù",
            "title_en": "Hidden Love",
            "type": "Drama",
            "genre": "Romantis, Kampus, Slice of Life",
            "year": 2023,
            "rating": 9.0,
            "difficulty_hsk": "HSK 2-3 (Mandarin sehari-hari sangat jelas)",
            "synopsis_id": "Kisah cinta remaja Sang Zhi terhadap sahabat kakaknya sejak masa sekolah hingga kuliah, penuh dialog harian yang mudah diikuti pemula.",
        },
        {
            "id": 2,
            "title_zh": "去有风的地方",
            "pinyin": "Qù Yǒu Fēng de Dìfang",
            "title_en": "Meet Yourself",
            "type": "Drama",
            "genre": "Healing, Slice of Life, Romantis",
            "year": 2023,
            "rating": 8.9,
            "difficulty_hsk": "HSK 3-4",
            "synopsis_id": "Perempuan pekerja kota yang beristirahat di desa indah Yunnan untuk memulihkan diri, kaya akan kosakata budaya dan kuliner lokal.",
        },
        {
            "id": 3,
            "title_zh": "开端",
            "pinyin": "Kāiduān",
            "title_en": "Reset",
            "type": "Drama",
            "genre": "Sci-Fi, Misteri, Thriller",
            "year": 2022,
            "rating": 8.8,
            "difficulty_hsk": "HSK 4",
            "synopsis_id": "Dua penumpang terjebak dalam lingkaran waktu di dalam bus kota yang selalu meledak dan harus memecahkan misteri untuk menyelamatkan semua orang.",
        },
        {
            "id": 4,
            "title_zh": "陈情令",
            "pinyin": "Chén Qíng Lìng",
            "title_en": "The Untamed",
            "type": "Drama",
            "genre": "Xianxia, Fantasi, Petualangan",
            "year": 2019,
            "rating": 9.1,
            "difficulty_hsk": "HSK 5-6 (banyak istilah klasik)",
            "synopsis_id": "Dua kultivator dari klan berbeda bersatu mengungkap konspirasi masa lalu dalam dunia persilatan dan sihir Tiongkok.",
        },
        {
            "id": 5,
            "title_zh": "苍兰诀",
            "pinyin": "Cāng Lán Jué",
            "title_en": "Love Between Fairy and Devil",
            "type": "Drama",
            "genre": "Xianxia, Romantis, Fantasi",
            "year": 2022,
            "rating": 8.7,
            "difficulty_hsk": "HSK 4-5",
            "synopsis_id": "Peri bunga berhati lembut secara tidak sengaja membebaskan penguasa iblis terkuat dan jiwa mereka saling terhubung.",
        },
        {
            "id": 6,
            "title_zh": "琅琊榜",
            "pinyin": "Lángyá Bǎng",
            "title_en": "Nirvana in Fire",
            "type": "Drama",
            "genre": "Sejarah, Politik, Strategi",
            "year": 2015,
            "rating": 9.4,
            "difficulty_hsk": "HSK 6",
            "synopsis_id": "Kisah strategi brilian seorang ahli taktik yang menyusun rencana panjang membersihkan nama baik keluarganya di istana kekaisaran.",
        },
        {
            "id": 7,
            "title_zh": "你好，李焕英",
            "pinyin": "Nǐ Hǎo, Lǐ Huànyīng",
            "title_en": "Hi, Mom",
            "type": "Film",
            "genre": "Komedi, Keluarga, Mengharukan",
            "year": 2021,
            "rating": 8.6,
            "difficulty_hsk": "HSK 3-4",
            "synopsis_id": "Seorang putri terlempar ke tahun 1981 dan bertemu ibunya semasa muda, mencoba membuat sang ibu hidup lebih bahagia.",
        },
    ],
    "culinary": [
        {
            "id": 1,
            "dish_zh": "麻婆豆腐",
            "pinyin": "Mápó Dòufu",
            "dish_id": "Tahu Mapo Sichuan",
            "region": "Sichuan",
            "flavor_profile": "Pedas, kebas (mala), gurih berempah",
            "main_ingredients": "Tahu sutra, cabai Sichuan, merica Sichuan (huajiao), saus kacang fermentasi (doubanjiang), daging cincang",
            "spicy_level": "Tinggi (Bisa pesan versi shao la / sedikit pedas)",
            "halal_note": "Versi tradisional memakai daging sapi atau babi; pastikan memesan daging sapi (牛肉) atau versi vegetarian untuk halal.",
            "description_id": "Hidangan legendaris khas Chengdu dengan tahu lembut dalam saus merah berkilau yang pedas dan beraroma merica Sichuan.",
        },
        {
            "id": 2,
            "dish_zh": "宫保鸡丁",
            "pinyin": "Gōngbǎo Jīdīng",
            "dish_id": "Ayam Kung Pao",
            "region": "Sichuan",
            "flavor_profile": "Pedas ringan, manis, asam, gurih",
            "main_ingredients": "Daging ayam dadu, kacang tanah goreng, cabai kering, daun bawang, cuka hitam",
            "spicy_level": "Sedang",
            "halal_note": "Berbahan dasar ayam; cek penggunaan arak masak (liaojiu) bila perlu.",
            "description_id": "Tumisan ayam potong dadu yang renyah berpadu kacang tanah dan cabai kering dengan keseimbangan rasa manis-asam-pedas.",
        },
        {
            "id": 3,
            "dish_zh": "兰州牛肉面",
            "pinyin": "Lánzhōu Niúròu Miàn",
            "dish_id": "Mi Sapi Tarik Lanzhou",
            "region": "Gansu (Barat Laut)",
            "flavor_profile": "Gurih kaldu bening, hangat, pedas minyak cabai opsional",
            "main_ingredients": "Mi tarik tangan, kaldu tulang sapi, irisan daging sapi, lobak putih, daun ketumbar, minyak cabai",
            "spicy_level": "Ringan hingga sedang",
            "halal_note": "Umumnya merupakan hidangan khas Muslim Hui Tiongkok (清真 / Qingzhen) yang halal.",
            "description_id": "Mi tarik segar dalam kuah kaldu sapi bening berempah dengan perpaduan warna putih lobak, hijau ketumbar, dan merah minyak cabai.",
        },
        {
            "id": 4,
            "dish_zh": "北京烤鸭",
            "pinyin": "Běijīng Kǎoyā",
            "dish_id": "Bebek Panggang Peking",
            "region": "Beijing",
            "flavor_profile": "Gurih kaya rasa, kulit renyah, manis saus hoisin",
            "main_ingredients": "Bebek panggang kulit renyah, kulit lumpia tipis, saus kacang manis, irisan mentimun, daun bawang",
            "spicy_level": "Tidak pedas",
            "halal_note": "Bebek panggang berbahan unggas; pastikan restoran bersertifikat halal bila diperlukan.",
            "description_id": "Kuliner kekaisaran ikonik dengan kulit bebek cokelat mengilap super renyah yang disantap bersama kulit tipis dan saus manis.",
        },
        {
            "id": 5,
            "dish_zh": "小笼包",
            "pinyin": "Xiǎolóngbāo",
            "dish_id": "Bakpao Sup Kukus (Xiaolongbao)",
            "region": "Jiangnan / Shanghai",
            "flavor_profile": "Gurih segar, kaya kaldu",
            "main_ingredients": "Kulit tipis gandum, isian daging dan kaldu jeli yang mencair saat dikukus, jahe iris, cuka hitam",
            "spicy_level": "Tidak pedas",
            "halal_note": "Secara tradisional memakai daging babi; tersedia varian kepiting atau ayam/sapi di restoran tertentu.",
            "description_id": "Pangsit kukus dalam keranjang bambu yang terkenal dengan semburan kuah kaldu panas gurih di dalam tiap gigitan.",
        },
        {
            "id": 6,
            "dish_zh": "番茄炒蛋",
            "pinyin": "Fānqié Chǎodàn",
            "dish_id": "Tumis Tomat Telur",
            "region": "Nasional (Rumahan)",
            "flavor_profile": "Manis asam segar, gurih lembut",
            "main_ingredients": "Tomat segar, telur ayam kocok, daun bawang, sedikit gula dan garam",
            "spicy_level": "Tidak pedas",
            "halal_note": "Menu rumahan ramah halal (telur & sayur).",
            "description_id": "Menu rumahan paling populer di Tiongkok yang cepat dibuat dan cocok dimakan dengan nasi putih hangat.",
        },
        {
            "id": 7,
            "dish_zh": "麻辣火锅",
            "pinyin": "Málà Huǒguō",
            "dish_id": "Hotpot Mala Pedas Chongqing/Sichuan",
            "region": "Sichuan & Chongqing",
            "flavor_profile": "Sangat pedas, kebas (mala), harum rempah",
            "main_ingredients": "Kaldu cabai dan merica Sichuan, irisan daging sapi tipis, tahu, jamur, akar teratai, sayuran segar",
            "spicy_level": "Sangat tinggi (bisa pilih kuah yuanyang / setengah pedas setengah kaldu bening)",
            "halal_note": "Banyak restoran menyediakan kuah kaldu minyak nabati/sapi halal; periksa dasar kuahnya terlebih dahulu.",
            "description_id": "Sajian makan bersama di mana bahan segar direbus langsung di meja dalam panci kuah mendidih penuh cabai dan rempah.",
        },
    ],
    "culinary_ingredients": [
        {
            "ingredient_zh": "八角",
            "ingredient_idn": "bunga lawang",
            "ingredient_category": "bumbu & saus",
            "kcal": 195.0,
            "protein_g": 3.8,
            "fat_g": 5.6,
            "carbs_g": 75.4,
            "fiber_g": 43.0,
            "sodium_mg": 14.7,
            "calcium_mg": 41.0,
            "iron_mg": 6.3,
            "vit_c_mg": None,
            "cholesterol_mg": None,
            "benefits": "Menghangatkan perut dan menambah aroma rempah pada sup atau semur.",
            "suitable_for": "Umum",
            "not_suitable_for": "Penderita panas dalam berat",
        },
        {
            "ingredient_zh": "豆腐",
            "ingredient_idn": "tahu",
            "ingredient_category": "protein nabati",
            "kcal": 81.0,
            "protein_g": 8.1,
            "fat_g": 3.7,
            "carbs_g": 4.2,
            "fiber_g": 0.4,
            "sodium_mg": 7.2,
            "calcium_mg": 164.0,
            "iron_mg": 1.9,
            "vit_c_mg": 0.0,
            "cholesterol_mg": 0.0,
            "benefits": "Sumber protein nabati dan kalsium yang mudah dicerna.",
            "suitable_for": "Vegetarian dan diet sehat",
            "not_suitable_for": "Alergi kedelai",
        },
    ],
    "products": [
        {
            "id": 1,
            "product_zh": "无线降噪蓝牙耳机",
            "pinyin": "Wúxiàn Jiàngzào Lányá Ěrjī",
            "product_id": "Headphone / Earbuds Bluetooth Peredam Bising (ANC)",
            "category": "Elektronik & Audio",
            "price_cny": 199.0,
            "platform": "Taobao / JD",
            "rating": 4.9,
            "key_specs_id": "Bluetooth 5.3, Active Noise Cancellation 40dB, baterai 30 jam, pengisian cepat USB-C",
            "buyer_phrase_zh": "请问这款耳机支持安卓和苹果手机吗？有保修吗？",
        },
        {
            "id": 2,
            "product_zh": "便携式保温杯 316不锈钢",
            "pinyin": "Biànxiéshì Bǎowēnbēi",
            "product_id": "Tumbler Termos Portabel Stainless 316",
            "category": "Rumah Tangga & Dapur",
            "price_cny": 68.0,
            "platform": "Tmall / Taobao",
            "rating": 4.8,
            "key_specs_id": "Kapasitas 500ml, bahan food-grade 316, tahan panas/dingin 12 jam, tutup anti bocor",
            "buyer_phrase_zh": "这个保温杯会漏水吗？买两个有优惠吗？",
        },
        {
            "id": 3,
            "product_zh": "中文书法毛笔文房四宝套装",
            "pinyin": "Zhōngwén Shūfǎ Máobǐ Tàozhuāng",
            "product_id": "Set Alat Kaligrafi Mandarin (Kuas, Tinta, Kertas Xuan)",
            "category": "Alat Tulis & Edukasi",
            "price_cny": 55.0,
            "platform": "Taobao / 1688",
            "rating": 4.8,
            "key_specs_id": "Isi 4 kuas bulu serigala/kambing, tinta botol, batu tinta, kertas latihan grid Mi-zi-ge",
            "buyer_phrase_zh": "请问这套毛笔适合初学者练习汉字吗？",
        },
        {
            "id": 4,
            "product_zh": "西湖龙井绿茶礼盒",
            "pinyin": "Xīhú Lóngjǐng Lǜchá Lǐhé",
            "product_id": "Paket Hadiah Teh Hijau Longjing Danau Barat",
            "category": "Makanan & Minuman",
            "price_cny": 128.0,
            "platform": "Tmall / JD",
            "rating": 4.9,
            "key_specs_id": "Berat bersih 250g dalam kaleng kedap udara, panen musim semi, cocok sebagai oleh-oleh",
            "buyer_phrase_zh": "请问这批茶叶是什么时候生产的？保质期多久？",
        },
        {
            "id": 5,
            "product_zh": "机械键盘无线三模",
            "pinyin": "Jīxiè Jiànpán Wúxiàn Sānmó",
            "product_id": "Keyboard Mekanik Wireless Tri-Mode",
            "category": "Elektronik & Komputer",
            "price_cny": 249.0,
            "platform": "JD / Taobao",
            "rating": 4.9,
            "key_specs_id": "Koneksi Kabel + Bluetooth + 2.4GHz, hot-swappable switch, lampu RGB, layout 75%",
            "buyer_phrase_zh": "请问这款键盘可以热插拔换轴吗？支持Mac系统吗？",
        },
        {
            "id": 6,
            "product_zh": "折叠轻便防晒晴雨伞",
            "pinyin": "Zhédié Qīngbiàn Qíngyǔsǎn",
            "product_id": "Payung Lipat Ringan Anti-UV & Hujan",
            "category": "Aksesori Harian",
            "price_cny": 39.0,
            "platform": "Taobao / Pinduoduo",
            "rating": 4.7,
            "key_specs_id": "Lapisan hitam UPF50+, berat 210g, rangka 8 tulang anti angin, tombol buka-tutup otomatis",
            "buyer_phrase_zh": "这把伞防晒效果怎么样？大风天容易坏吗？",
        },
        {
            "id": 7,
            "product_zh": "HSK标准教程练习册全套",
            "pinyin": "HSK Biāozhǔn Jiàochéng Liànxícè",
            "product_id": "Buku Latihan Resmi HSK Standard Course",
            "category": "Buku & Edukasi",
            "price_cny": 45.0,
            "platform": "JD / Tmall",
            "rating": 4.9,
            "key_specs_id": "Tersedia Level 1-6, dilengkapi QR audio MP3, kunci jawaban, dan latihan menulis Hanzi",
            "buyer_phrase_zh": "请问这套书包含音频资料和答案吗？是正版的吗？",
        },
    ],
}


def _quote_ident(name: str) -> str:
    """Meng-quote identifier SQLite dengan tanda kutip ganda agar aman dari SQL keywords."""
    return '"' + str(name).replace('"', '""') + '"'


def normalize_column_names(columns: List[Any]) -> List[str]:
    """Menormalisasi header kolom CSV: lowercase, underscore, bebas duplikat/kosong."""
    normalized: List[str] = []
    used: set[str] = set()

    for idx, raw_col in enumerate(columns, start=1):
        text = str(raw_col if raw_col is not None else "").strip().lower()
        text = re.sub(r"[\s\-/\\.,:;!?()\[\]{}'\"`@#$%^&*+=|~<>]+", "_", text)
        text = re.sub(r"[^a-z0-9_]", "", text)
        text = re.sub(r"_+", "_", text).strip("_")
        if not text:
            text = f"col_{idx}"

        candidate = text
        suffix = 2
        while candidate in used:
            candidate = f"{text}_{suffix}"
            suffix += 1
        used.add(candidate)
        normalized.append(candidate)

    return normalized


JUNK_COLUMN_SUBSTRINGS: Tuple[str, ...] = (
    "url",
    "link",
    "img",
    "image",
    "photo",
    "uuid",
    "unnamed",
)
MAX_FALLBACK_COLUMNS = 6
MAX_CELL_CHARS = 1500

_COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "level": ("hsk_level", "level", "hsk", "grade", "difficulty_hsk"),
    "hsk_level": ("hsk_level", "level", "hsk", "grade", "difficulty_hsk"),
    "price": (
        "discount_price_cny",
        "discounted_price",
        "price_cny",
        "price_cny_sim",
        "original_price_cny",
        "price",
        "price_usd",
        "price_idr",
        "cost",
        "amount",
        "actual_price",
    ),
    "year": ("year", "release_year", "aired_year", "publish_year"),
    "rating": ("rating_mdl", "rating_avg", "rating_5", "rating", "score", "imdb_rating", "douban_rating"),
    "title_zh": ("title_native", "title_zh", "chinese_title", "native_title"),
    "dish_zh": ("dish_name_zh", "dish_zh", "chinese_name", "name_zh"),
    "product_zh": ("product_name_zh", "product_zh", "name_zh"),
    "strokes": ("stroke_count", "strokes", "total_strokes", "stroke"),
    "stroke_count": ("stroke_count", "strokes", "total_strokes", "stroke"),
    "flavor": ("flavor_idn", "flavor_zh", "flavor", "flavor_profile", "taste", "spicy_level"),
    "ingredient": ("ingredient", "ingredients", "main_ingredients", "primary_ingredient_idn", "primary_ingredient_zh"),
    "duration": ("duration_min", "total_runtime_min", "duration", "runtime"),
    "genre": ("genre", "genres", "listed_in", "category", "tags"),
    "region": ("region", "cuisine", "origin", "province", "area"),
    "category": ("category", "categories", "type", "topic"),
    "radical": ("radical", "bushou"),
}


def _resolve_db_path(db_path: Optional[Union[Path, str]] = None) -> Path:
    """Mengonversi argumen db_path menjadi objek Path dengan fallback DB_PATH."""
    if db_path is None:
        return DB_PATH
    return db_path if isinstance(db_path, Path) else Path(db_path)


def _connect(db_path: Optional[Union[Path, str]] = None) -> sqlite3.Connection:
    """Membuka koneksi sqlite3 dengan timeout 15s dan row_factory dict-like."""
    target = _resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    return conn


def _read_csv_safely(csv_path: Path) -> pd.DataFrame:
    """Membaca file CSV secara aman dengan fallback encoding dan normalisasi header."""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            df = pd.read_csv(csv_path, encoding=encoding)
            if not df.empty or len(df.columns) > 0:
                df.columns = normalize_column_names(list(df.columns))
            return df
        except UnicodeDecodeError:
            continue
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    return pd.DataFrame()


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    """Mengambil daftar nama kolom aktual dari tabel SQLite."""
    rows = conn.execute(f"PRAGMA table_info({_quote_ident(table_name)})").fetchall()
    return [str(row["name"]) for row in rows]


def _sync_fts_table(
    conn: sqlite3.Connection,
    table_name: str,
    columns: List[str],
) -> None:
    """Membuat dan menyinkronkan tabel virtual FTS5 pendamping (<table_name>_fts)."""
    if not columns:
        return

    fts_table = f"{table_name}_fts"
    expected_fts_cols = [f"f_{col}" for col in columns]
    existing_fts_cols = _get_table_columns(conn, fts_table)

    if existing_fts_cols and existing_fts_cols != expected_fts_cols:
        conn.execute(f"DROP TABLE IF EXISTS {_quote_ident(fts_table)}")
        existing_fts_cols = []

    if not existing_fts_cols:
        fts_col_defs = ", ".join(_quote_ident(fc) for fc in expected_fts_cols)
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS {_quote_ident(fts_table)} "
            f"USING fts5({fts_col_defs}, tokenize='unicode61')"
        )

    conn.execute(f"DELETE FROM {_quote_ident(fts_table)}")
    fts_insert_cols = ", ".join(_quote_ident(fc) for fc in expected_fts_cols)
    select_exprs = ", ".join(
        f"COALESCE(CAST({_quote_ident(col)} AS TEXT), '')" for col in columns
    )
    conn.execute(
        f"INSERT INTO {_quote_ident(fts_table)} (rowid, {fts_insert_cols}) "
        f"SELECT rowid, {select_exprs} FROM {_quote_ident(table_name)}"
    )


def _ensure_ingestion_meta_schema(conn: sqlite3.Connection) -> None:
    """Membuat atau memigrasi tabel `_ingestion_meta` termasuk kolom sidik jari CSV."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS _ingestion_meta (
            table_name TEXT PRIMARY KEY,
            csv_file TEXT NOT NULL,
            source TEXT NOT NULL,
            row_count INTEGER NOT NULL,
            csv_path TEXT NOT NULL DEFAULT '',
            csv_size INTEGER NOT NULL DEFAULT 0,
            csv_mtime_ns INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    meta_cols = set(_get_table_columns(conn, "_ingestion_meta"))
    if "csv_path" not in meta_cols:
        conn.execute("ALTER TABLE _ingestion_meta ADD COLUMN csv_path TEXT NOT NULL DEFAULT ''")
    if "csv_size" not in meta_cols:
        conn.execute("ALTER TABLE _ingestion_meta ADD COLUMN csv_size INTEGER NOT NULL DEFAULT 0")
    if "csv_mtime_ns" not in meta_cols:
        conn.execute("ALTER TABLE _ingestion_meta ADD COLUMN csv_mtime_ns INTEGER NOT NULL DEFAULT 0")


def _get_csv_fingerprint(csv_path: Path) -> Tuple[str, str, int, int]:
    """Mengembalikan `(source, resolved_path, size, mtime_ns)` untuk file CSV di disk."""
    try:
        if csv_path.exists() and csv_path.is_file():
            st = csv_path.stat()
            if st.st_size > 0:
                return ("csv", str(csv_path.resolve()), int(st.st_size), int(st.st_mtime_ns))
    except OSError:
        pass
    return ("dummy_fallback", "", 0, 0)


def init_db(db_path: Optional[Union[Path, str]] = None, force: bool = False) -> Dict[str, Any]:
    """Inisialisasi SQLite mandarin.db: import CSV dari data/, dummy fallback, & FTS5 berbasis sidik jari CSV."""
    target = _resolve_db_path(db_path)
    conn = _connect(target)
    table_summary: Dict[str, Dict[str, Any]] = {}
    did_write = False
    meta_schema_ready = False

    try:
        existing_tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        existing_meta: Dict[str, Dict[str, Any]] = {}
        if "_ingestion_meta" in existing_tables:
            meta_cols = set(_get_table_columns(conn, "_ingestion_meta"))
            has_fp_cols = {"csv_path", "csv_size", "csv_mtime_ns"}.issubset(meta_cols)
            meta_schema_ready = has_fp_cols
            if has_fp_cols:
                for row in conn.execute(
                    "SELECT table_name, csv_file, source, row_count, csv_path, csv_size, csv_mtime_ns "
                    "FROM _ingestion_meta"
                ).fetchall():
                    existing_meta[str(row["table_name"])] = dict(row)

        for table_name, csv_filename in TABLE_CSV_MAP.items():
            csv_path = get_data_path(csv_filename)
            expected_source, cur_csv_path, cur_csv_size, cur_csv_mtime_ns = _get_csv_fingerprint(csv_path)

            if (
                not force
                and table_name in existing_tables
                and f"{table_name}_fts" in existing_tables
                and table_name in existing_meta
            ):
                meta = existing_meta[table_name]
                if (
                    meta.get("csv_file") == csv_filename
                    and meta.get("source") == expected_source
                    and str(meta.get("csv_path") or "") == cur_csv_path
                    and int(meta.get("csv_size") or 0) == cur_csv_size
                    and int(meta.get("csv_mtime_ns") or 0) == cur_csv_mtime_ns
                ):
                    actual_columns = _get_table_columns(conn, table_name)
                    fts_columns = _get_table_columns(conn, f"{table_name}_fts")
                    expected_fts_cols = [f"f_{c}" for c in actual_columns]
                    if actual_columns and fts_columns == expected_fts_cols:
                        cnt_row = conn.execute(
                            f"SELECT COUNT(*) AS cnt FROM {_quote_ident(table_name)}"
                        ).fetchone()
                        actual_count = int(cnt_row["cnt"] or 0) if cnt_row else 0
                        if actual_count > 0:
                            table_summary[table_name] = {
                                "row_count": actual_count,
                                "source": expected_source,
                                "columns": actual_columns,
                                "csv_file": csv_filename,
                                "skipped": True,
                            }
                            continue

            if not meta_schema_ready:
                _ensure_ingestion_meta_schema(conn)
                meta_schema_ready = True

            df = pd.DataFrame()
            source = "dummy_fallback"

            if expected_source == "csv":
                loaded_df = _read_csv_safely(csv_path)
                if not loaded_df.empty:
                    df = loaded_df
                    source = "csv"

            if df.empty:
                df = pd.DataFrame(FALLBACK_DATA.get(table_name, []))
                source = "dummy_fallback"
                saved_path, saved_size, saved_mtime_ns = "", 0, 0
            else:
                saved_path, saved_size, saved_mtime_ns = cur_csv_path, cur_csv_size, cur_csv_mtime_ns

            df.columns = normalize_column_names(list(df.columns))
            df.to_sql(table_name, conn, if_exists="replace", index=False)

            actual_columns = _get_table_columns(conn, table_name)
            _sync_fts_table(conn, table_name, actual_columns)

            row_count = int(len(df))
            conn.execute(
                """
                INSERT INTO _ingestion_meta (
                    table_name, csv_file, source, row_count, csv_path, csv_size, csv_mtime_ns
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(table_name) DO UPDATE SET
                    csv_file = excluded.csv_file,
                    source = excluded.source,
                    row_count = excluded.row_count,
                    csv_path = excluded.csv_path,
                    csv_size = excluded.csv_size,
                    csv_mtime_ns = excluded.csv_mtime_ns
                """,
                (table_name, csv_filename, source, row_count, saved_path, saved_size, saved_mtime_ns),
            )
            did_write = True
            table_summary[table_name] = {
                "row_count": row_count,
                "source": source,
                "columns": actual_columns,
                "csv_file": csv_filename,
                "skipped": False,
            }

        if did_write:
            conn.commit()
    finally:
        conn.close()

    return {
        "db_path": str(target),
        "tables": table_summary,
    }


def ensure_db_initialized(db_path: Optional[Union[Path, str]] = None) -> None:
    """Memastikan mandarin.db beserta ke-7 tabel utama dan tabel FTS5 sudah tersedia."""
    target = _resolve_db_path(db_path)
    if not target.exists():
        init_db(target)
        return

    conn = _connect(target)
    try:
        existing = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    finally:
        conn.close()

    required_tables = set(TABLE_CSV_MAP.keys()) | {f"{t}_fts" for t in TABLE_CSV_MAP}
    if not required_tables.issubset(existing):
        init_db(target)


def _is_junk_column(col_name: str) -> bool:
    lowered = col_name.lower()
    if lowered in {"id", "index"}:
        return True
    return any(sub in lowered for sub in JUNK_COLUMN_SUBSTRINGS)


def resolve_columns(
    actual_columns: List[str],
    selected_columns: Optional[List[str]] = None,
) -> List[str]:
    """Mengembalikan daftar kolom whitelist yang valid, atau fallback aman <= 6 kolom non-junk."""
    if not actual_columns:
        return []

    actual_lookup = {col.lower(): col for col in actual_columns}

    if selected_columns:
        matched: List[str] = []
        seen: set[str] = set()
        for raw_col in selected_columns:
            norm = normalize_column_names([raw_col])[0] if raw_col else ""
            actual = actual_lookup.get(str(raw_col).strip().lower()) or actual_lookup.get(norm)
            if actual and actual not in seen:
                seen.add(actual)
                matched.append(actual)
        if matched:
            return matched

    non_junk = [col for col in actual_columns if not _is_junk_column(col)]
    if non_junk:
        return non_junk[:MAX_FALLBACK_COLUMNS]
    return actual_columns[:MAX_FALLBACK_COLUMNS]


def _format_cell_value(value: Any) -> Any:
    """Mempertahankan isi sel secara utuh dan hanya membatasi anomali korup > 1500 karakter."""
    if isinstance(value, str) and len(value) > MAX_CELL_CHARS:
        return value[: MAX_CELL_CHARS - 3] + "..."
    return value


def _format_row(row: sqlite3.Row, columns: List[str]) -> Dict[str, Any]:
    """Mengubah sqlite3.Row menjadi dict hanya untuk kolom whitelist terpilih."""
    row_keys = set(row.keys())
    return {
        col: _format_cell_value(row[col])
        for col in columns
        if col in row_keys
    }


_GENERIC_QUERY_INTENT_WORDS = {
    "hsk", "level", "kuis", "quiz", "flashcard", "kosakata", "vocab", "vocabulary",
    "soal", "latihan", "ujian", "materi", "hafalan", "pelajaran", "belajar",
    "mudah", "hafal", "dihafal", "menghafal", "kata", "katanya", "coba", "ajari",
    "pemula", "beserta", "dasar",
    "makanan", "masakan", "hidangan", "kuliner", "menu", "rekomendasi", "rekomendasikan",
    "drama", "film", "tontonan", "serial", "produk", "barang", "kalimat",
    "contoh", "terjemahan", "tiongkok", "china", "mandarin", "indonesia", "bahasa",
    "khas", "goresan", "hanzi", "karakter", "aksara", "lengkap", "pinyin",
    "artinya", "arti", "daftar", "list", "murah", "terbaik", "populer",
    "beri", "berikan", "kasih", "tampilkan", "tunjukkan", "sebutkan", "buat", "buatkan",
    "tolong", "carikan", "cari", "yang", "saya", "untuk", "dengan", "apa", "bagaimana",
}
_GENERIC_INTENT_WORDS = _GENERIC_QUERY_INTENT_WORDS


def _resolve_column_name(
    key: str,
    actual_columns: List[str],
) -> Optional[str]:
    """Mencocokkan nama kolom filter/sort dengan kolom aktual tabel, alias umum, atau substring aman."""
    if not key or not actual_columns:
        return None
    actual_lookup = {col.lower(): col for col in actual_columns}
    cleaned = key.strip().lower()
    if cleaned in actual_lookup:
        return actual_lookup[cleaned]

    norm = normalize_column_names([cleaned])[0]
    if norm in actual_lookup:
        return actual_lookup[norm]

    for alias in _COLUMN_ALIASES.get(cleaned, ()) + _COLUMN_ALIASES.get(norm, ()):
        if alias in actual_lookup:
            return actual_lookup[alias]

    if cleaned in ("level", "hsk_level", "hsk"):
        for col in actual_columns:
            low = col.lower()
            if "hsk" in low and "level" in low:
                return col
        for col in actual_columns:
            if "level" in col.lower():
                return col
        for col in actual_columns:
            if "hsk" in col.lower():
                return col
    elif cleaned == "price":
        for col in actual_columns:
            if "price" in col.lower():
                return col
    elif cleaned == "year":
        for col in actual_columns:
            if "year" in col.lower():
                return col
    elif cleaned in ("strokes", "stroke_count", "stroke"):
        for col in actual_columns:
            if "stroke" in col.lower():
                return col

    return None


def _numeric_guard_sql(col_sql: str) -> str:
    """Ekspresi SQL untuk memastikan isi kolom aman di-cast ke angka REAL."""
    return (
        f"({col_sql} IS NOT NULL AND TRIM(CAST({col_sql} AS TEXT)) != '' "
        f"AND (typeof({col_sql}) IN ('integer', 'real') "
        f"OR TRIM(CAST({col_sql} AS TEXT)) GLOB '[-+0-9]*'))"
    )


def _build_filter_clauses(
    filters: Optional[Dict[str, Any]],
    actual_columns: List[str],
    table_alias: str = "",
) -> Tuple[List[str], List[Any]]:
    """Menyusun klausa WHERE SQL terparameterisasi untuk level HSK fleksibel, rentang numerik, dan substring."""
    if not filters:
        return [], []

    prefix = f"{_quote_ident(table_alias)}." if table_alias else ""
    clauses: List[str] = []
    params: List[Any] = []

    for raw_key, value in filters.items():
        if value is None:
            continue
        str_val = str(value).strip()
        if str_val == "":
            continue

        key_lower = str(raw_key).strip().lower()
        op: Optional[str] = None
        base_key = key_lower

        if key_lower.startswith("min_") and len(key_lower) > 4:
            op = ">="
            base_key = key_lower[4:]
        elif key_lower.startswith("max_") and len(key_lower) > 4:
            op = "<="
            base_key = key_lower[4:]

        actual_col = _resolve_column_name(base_key, actual_columns)
        if not actual_col:
            continue

        col_sql = f"{prefix}{_quote_ident(actual_col)}"

        if op in (">=", "<="):
            try:
                num_val = float(value)
            except (TypeError, ValueError):
                continue
            clauses.append(
                f"{_numeric_guard_sql(col_sql)} AND CAST(TRIM(CAST({col_sql} AS TEXT)) AS REAL) {op} ?"
            )
            params.append(num_val)
            continue

        level_match = re.match(
            r"^(?:hsk[\s_\-]*level[\s_\-]*|hsk[\s_\-]*|level[\s_\-]*)?([1-9])(?:\.0+)?$",
            str_val,
            re.IGNORECASE,
        )
        is_level_col = base_key in ("level", "hsk_level", "hsk") or (
            "level" in actual_col.lower() or "hsk" in actual_col.lower()
        )
        if is_level_col and level_match:
            digit = level_match.group(1)
            norm_text_sql = (
                f"REPLACE(REPLACE(LOWER(TRIM(COALESCE(CAST({col_sql} AS TEXT), ''))), '-', ' '), '_', ' ')"
            )
            num_eq_sql = (
                f"((typeof({col_sql}) IN ('integer', 'real') OR TRIM(CAST({col_sql} AS TEXT)) GLOB '[0-9]*') "
                f"AND CAST(TRIM(CAST({col_sql} AS TEXT)) AS REAL) = ?)"
            )
            clauses.append(f"({norm_text_sql} IN (?, ?, ?, ?, ?) OR {num_eq_sql})")
            params.extend(
                [digit, f"hsk {digit}", f"hsk{digit}", f"level {digit}", f"hsk level {digit}", float(digit)]
            )
            continue

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            clauses.append(
                f"{_numeric_guard_sql(col_sql)} AND CAST(TRIM(CAST({col_sql} AS TEXT)) AS REAL) = ?"
            )
            params.append(float(value))
            continue

        norm_col_sql = (
            f"REPLACE(REPLACE(LOWER(COALESCE(CAST({col_sql} AS TEXT), '')), '_', ' '), '-', ' ')"
        )
        norm_val = re.sub(r"[_\-]+", " ", str_val.lower()).strip()
        clauses.append(f"{norm_col_sql} LIKE ?")
        params.append(f"%{norm_val}%")

    return clauses, params


def _is_generic_query_with_filters(raw_query: str, filter_clauses: List[str]) -> bool:
    """Mengembalikan True jika query hanya kata niat umum sedangkan filter terstruktur sudah aktif."""
    if not filter_clauses or not raw_query.strip():
        return False
    if re.search(r"[\u4e00-\u9fff]", raw_query):
        return False
    words = re.findall(r"[A-Za-z0-9_]+", raw_query.lower())
    if not words:
        return True
    return all(
        word in _STOPWORDS
        or word in _GENERIC_QUERY_INTENT_WORDS
        or re.fullmatch(r"[1-9]", word)
        for word in words
    )


def _extract_tokens(search_query: str, extract_cjk_chars: bool) -> List[str]:
    """Memecah query menjadi token pencarian relevan dan karakter Hanzi individual."""
    tokens: List[str] = []
    seen: set[str] = set()

    if extract_cjk_chars:
        for ch in re.findall(r"[\u4e00-\u9fff]", search_query):
            if ch not in seen:
                seen.add(ch)
                tokens.append(ch)

    for cjk_seq in re.findall(r"[\u4e00-\u9fff]+", search_query):
        if cjk_seq not in seen:
            seen.add(cjk_seq)
            tokens.append(cjk_seq)

    for word in re.findall(r"[A-Za-z0-9_]+", search_query.lower()):
        if len(word) >= 2 and word not in _STOPWORDS and word not in seen:
            seen.add(word)
            tokens.append(word)

    return tokens


def _build_fts5_query(raw_query: str) -> str:
    """Menyusun ekspresi FTS5 MATCH yang aman dari karakter sintaks FTS5."""
    cleaned = re.sub(r"[\"*:\-\(\)\^\+~{}\[\]\\/|!@#$%&=<>?,.;']+", " ", raw_query or "")
    cjk_tokens = re.findall(r"[\u4e00-\u9fff]+", cleaned)
    latin_tokens = [
        tok
        for tok in re.findall(r"[A-Za-z0-9_]+", cleaned.lower())
        if len(tok) >= 2 and tok not in _STOPWORDS and tok not in {"and", "or", "not", "near"}
    ]

    ordered: List[str] = []
    seen: set[str] = set()
    for tok in [*cjk_tokens, *latin_tokens]:
        if tok not in seen:
            seen.add(tok)
            ordered.append(tok)

    if not ordered:
        fallback_tokens = [
            tok
            for tok in re.findall(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]+", cleaned.lower())
            if tok not in {"and", "or", "not", "near"}
        ]
        for tok in fallback_tokens:
            if tok not in seen:
                seen.add(tok)
                ordered.append(tok)

    return " OR ".join(f'"{tok}"' for tok in ordered)


def search_table_ranked(
    table_name: str,
    query: str = "",
    selected_columns: Optional[List[str]] = None,
    filters: Optional[Dict[str, Any]] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
    extract_cjk_chars: bool = False,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Menjalankan precision retrieval berperingkat (CJK / FTS5 BM25 / LIKE fallback) dengan whitelist kolom."""
    if table_name not in TABLE_CSV_MAP:
        raise ValueError(f"Nama tabel tidak valid: {table_name}")

    ensure_db_initialized(db_path)
    safe_limit = max(1, min(int(limit), 20))
    conn = _connect(db_path)

    try:
        actual_columns = _get_table_columns(conn, table_name)
        if not actual_columns:
            return []

        output_columns = resolve_columns(actual_columns, selected_columns)
        if not output_columns:
            return []

        select_cols_sql = ", ".join(f"t.{_quote_ident(col)}" for col in output_columns)
        filter_clauses, filter_params = _build_filter_clauses(
            filters=filters,
            actual_columns=actual_columns,
            table_alias="t",
        )

        sort_col = _resolve_column_name(sort_by or "", actual_columns) if sort_by else None
        sort_dir = "DESC" if sort_desc else "ASC"
        explicit_sort_sql = (
            f"t.{_quote_ident(sort_col)} {sort_dir}, t.rowid ASC" if sort_col else None
        )

        raw_query = (query or "").strip()

        # 1. Prioritas CJK per karakter (khususnya untuk hanzi_stroke)
        if extract_cjk_chars and raw_query:
            cjk_chars: List[str] = []
            seen_chars: set[str] = set()
            for ch in re.findall(r"[\u4e00-\u9fff]", raw_query):
                if ch not in seen_chars:
                    seen_chars.add(ch)
                    cjk_chars.append(ch)

            if cjk_chars:
                searchable_cols = [c for c in actual_columns if not _is_junk_column(c)] or output_columns
                score_parts: List[str] = []
                score_params: List[Any] = []
                for ch in cjk_chars:
                    exact_checks = [
                        f"TRIM(COALESCE(CAST(t.{_quote_ident(c)} AS TEXT), '')) = ?"
                        for c in searchable_cols
                    ]
                    like_checks = [
                        f"COALESCE(CAST(t.{_quote_ident(c)} AS TEXT), '') LIKE ?"
                        for c in searchable_cols
                    ]
                    score_parts.append(
                        f"(CASE WHEN ({' OR '.join(exact_checks)}) THEN 10 "
                        f"WHEN ({' OR '.join(like_checks)}) THEN 1 ELSE 0 END)"
                    )
                    score_params.extend([ch] * len(searchable_cols))
                    score_params.extend([f"%{ch}%"] * len(searchable_cols))

                score_expr = " + ".join(score_parts)
                all_where = [f"({score_expr}) > 0", *filter_clauses]
                order_sql = explicit_sort_sql or "_cjk_score DESC, t.rowid ASC"
                cjk_sql = (
                    f"SELECT {select_cols_sql}, ({score_expr}) AS _cjk_score "
                    f"FROM {_quote_ident(table_name)} AS t "
                    f"WHERE {' AND '.join(all_where)} "
                    f"ORDER BY {order_sql} LIMIT ?"
                )
                cjk_params = score_params + score_params + filter_params + [safe_limit]
                rows = conn.execute(cjk_sql, cjk_params).fetchall()
                if rows:
                    return [_format_row(row, output_columns) for row in rows]

        # 2. Pencarian FTS5 BM25
        if raw_query:
            fts_query = _build_fts5_query(raw_query)
            if fts_query:
                fts_table = f"{table_name}_fts"
                fts_table_q = _quote_ident(fts_table)
                and_filters = f"AND {' AND '.join(filter_clauses)}" if filter_clauses else ""
                order_sql = explicit_sort_sql or f"bm25({fts_table_q}) ASC, t.rowid ASC"
                fts_sql = (
                    f"SELECT {select_cols_sql} "
                    f"FROM {_quote_ident(table_name)} AS t "
                    f"INNER JOIN {fts_table_q} ON t.rowid = {fts_table_q}.rowid "
                    f"WHERE {fts_table_q} MATCH ? {and_filters} "
                    f"ORDER BY {order_sql} LIMIT ?"
                )
                try:
                    fts_rows = conn.execute(
                        fts_sql, [fts_query, *filter_params, safe_limit]
                    ).fetchall()
                    if fts_rows:
                        return [_format_row(row, output_columns) for row in fts_rows]
                except sqlite3.OperationalError:
                    pass

            # 3. Fallback LIKE terparameterisasi pada kolom terpilih (substring / CJK tanpa spasi)
            like_tokens = _extract_tokens(raw_query, extract_cjk_chars=extract_cjk_chars)
            if not like_tokens:
                cleaned_raw = re.sub(r"[\"*:\-\(\)\^\+~{}\[\]\\/|!@#$%&=<>?,.;']+", " ", raw_query).strip()
                if cleaned_raw:
                    like_tokens = [cleaned_raw]

            if like_tokens:
                like_score_parts: List[str] = []
                like_params: List[Any] = []
                for token in like_tokens:
                    per_col = [
                        f"LOWER(COALESCE(CAST(t.{_quote_ident(col)} AS TEXT), '')) LIKE ?"
                        for col in output_columns
                    ]
                    like_score_parts.append(
                        f"(CASE WHEN ({' OR '.join(per_col)}) THEN 1 ELSE 0 END)"
                    )
                    pattern = f"%{token.lower()}%"
                    like_params.extend([pattern] * len(output_columns))

                like_score_expr = " + ".join(like_score_parts)
                all_where = [f"({like_score_expr}) > 0", *filter_clauses]
                order_sql = explicit_sort_sql or "_like_score DESC, t.rowid ASC"
                like_sql = (
                    f"SELECT {select_cols_sql}, ({like_score_expr}) AS _like_score "
                    f"FROM {_quote_ident(table_name)} AS t "
                    f"WHERE {' AND '.join(all_where)} "
                    f"ORDER BY {order_sql} LIMIT ?"
                )
                all_like_params = like_params + like_params + filter_params + [safe_limit]
                like_rows = conn.execute(like_sql, all_like_params).fetchall()
                if like_rows:
                    return [_format_row(row, output_columns) for row in like_rows]

            # Automatic Filter-Relaxation: jika query + filters menghasilkan 0 baris
            # tetapi filters terstruktur aktif, longgarkan query="" dan jalankan filters saja.
            if not filter_clauses:
                return []

        # 4. Query kosong -> kembalikan baris terurut sesuai filter/sort
        where_sql = f"WHERE {' AND '.join(filter_clauses)}" if filter_clauses else ""
        order_sql = explicit_sort_sql or "t.rowid ASC"
        plain_sql = (
            f"SELECT {select_cols_sql} FROM {_quote_ident(table_name)} AS t "
            f"{where_sql} ORDER BY {order_sql} LIMIT ?"
        )
        rows = conn.execute(plain_sql, [*filter_params, safe_limit]).fetchall()
        return [_format_row(row, output_columns) for row in rows]
    finally:
        conn.close()


def query_table(
    table_name: str,
    search_query: str = "",
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 5,
    extract_cjk_chars: bool = False,
    selected_columns: Optional[List[str]] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Wrapper kompatibel ke belakang yang mendelegasikan pencarian ke search_table_ranked."""
    return search_table_ranked(
        table_name=table_name,
        query=search_query,
        selected_columns=selected_columns,
        filters=filters,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
        extract_cjk_chars=extract_cjk_chars,
        db_path=db_path,
    )


def get_table_aggregate(
    table_name: str,
    group_by_col: Optional[str] = None,
    numeric_col: Optional[str] = None,
    filters: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menghitung COUNT, MIN, MAX, AVG, dan distribusi GROUP BY secara deterministik di SQLite."""
    if table_name not in TABLE_CSV_MAP:
        raise ValueError(f"Nama tabel tidak valid: {table_name}")

    ensure_db_initialized(db_path)
    conn = _connect(db_path)

    try:
        actual_columns = _get_table_columns(conn, table_name)
        if not actual_columns:
            return {
                "table": table_name,
                "total_count": 0,
                "filters_applied": filters or {},
                "available_columns": [],
                "group_by_column": None,
                "groups": [],
                "numeric_stats": None,
            }

        filter_clauses, filter_params = _build_filter_clauses(
            filters=filters,
            actual_columns=actual_columns,
            table_alias="",
        )
        where_sql = f"WHERE {' AND '.join(filter_clauses)}" if filter_clauses else ""

        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM {_quote_ident(table_name)} {where_sql}",
            filter_params,
        ).fetchone()
        total_count = int(total_row["cnt"]) if total_row else 0

        resolved_numeric = (
            _resolve_column_name(numeric_col, actual_columns) if numeric_col else None
        )
        numeric_stats: Optional[Dict[str, Any]] = None
        if resolved_numeric:
            num_q = _quote_ident(resolved_numeric)
            num_where_parts = [*filter_clauses, _numeric_guard_sql(num_q)]
            num_where_sql = f"WHERE {' AND '.join(num_where_parts)}"
            num_row = conn.execute(
                f"SELECT COUNT(*) AS cnt, MIN(CAST(TRIM(CAST({num_q} AS TEXT)) AS REAL)) AS min_val, "
                f"MAX(CAST(TRIM(CAST({num_q} AS TEXT)) AS REAL)) AS max_val, "
                f"AVG(CAST(TRIM(CAST({num_q} AS TEXT)) AS REAL)) AS avg_val "
                f"FROM {_quote_ident(table_name)} {num_where_sql}",
                filter_params,
            ).fetchone()
            if num_row and int(num_row["cnt"] or 0) > 0:
                numeric_stats = {
                    "column": resolved_numeric,
                    "count": int(num_row["cnt"]),
                    "min": round(float(num_row["min_val"]), 2),
                    "max": round(float(num_row["max_val"]), 2),
                    "avg": round(float(num_row["avg_val"]), 2),
                }
            else:
                numeric_stats = {
                    "column": resolved_numeric,
                    "count": 0,
                    "min": None,
                    "max": None,
                    "avg": None,
                }

        resolved_group = (
            _resolve_column_name(group_by_col, actual_columns) if group_by_col else None
        )
        groups: List[Dict[str, Any]] = []
        if resolved_group:
            grp_q = _quote_ident(resolved_group)
            grp_select = f"COALESCE(CAST({grp_q} AS TEXT), '(kosong)') AS group_value, COUNT(*) AS cnt"
            if resolved_numeric:
                num_q = _quote_ident(resolved_numeric)
                grp_select += (
                    f", MIN(CASE WHEN typeof({num_q}) IN ('integer','real') OR TRIM(CAST({num_q} AS TEXT)) GLOB '[-+0-9]*' THEN CAST({num_q} AS REAL) END) AS min_val"
                    f", MAX(CASE WHEN typeof({num_q}) IN ('integer','real') OR TRIM(CAST({num_q} AS TEXT)) GLOB '[-+0-9]*' THEN CAST({num_q} AS REAL) END) AS max_val"
                    f", AVG(CASE WHEN typeof({num_q}) IN ('integer','real') OR TRIM(CAST({num_q} AS TEXT)) GLOB '[-+0-9]*' THEN CAST({num_q} AS REAL) END) AS avg_val"
                )
            grp_rows = conn.execute(
                f"SELECT {grp_select} FROM {_quote_ident(table_name)} {where_sql} "
                f"GROUP BY group_value ORDER BY cnt DESC, group_value ASC LIMIT 50",
                filter_params,
            ).fetchall()
            for r in grp_rows:
                entry: Dict[str, Any] = {
                    "value": r["group_value"],
                    "count": int(r["cnt"]),
                }
                if resolved_numeric and r["avg_val"] is not None:
                    entry["min"] = round(float(r["min_val"]), 2)
                    entry["max"] = round(float(r["max_val"]), 2)
                    entry["avg"] = round(float(r["avg_val"]), 2)
                groups.append(entry)

        return {
            "table": table_name,
            "total_count": total_count,
            "filters_applied": filters or {},
            "available_columns": actual_columns,
            "group_by_column": resolved_group,
            "groups": groups,
            "numeric_stats": numeric_stats,
        }
    finally:
        conn.close()


def check_db_connection(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Memeriksa kesehatan koneksi SQLite dan ketersediaan tabel."""
    target = db_path or DB_PATH
    try:
        ensure_db_initialized(target)
        conn = _connect(target)
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
        return {"status": "connected", "path": str(target)}
    except Exception as exc:  # pragma: no cover - defensive health report
        return {"status": "error", "path": str(target), "detail": str(exc)}


def get_db_stats(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Mengembalikan row_count, source ('csv' / 'dummy_fallback'), dan daftar columns aktual."""
    target = db_path or DB_PATH
    ensure_db_initialized(target)
    conn = _connect(target)

    tables_stats: Dict[str, Dict[str, Any]] = {}
    total_rows = 0

    try:
        meta_rows = {}
        try:
            for row in conn.execute("SELECT table_name, csv_file, source FROM _ingestion_meta").fetchall():
                meta_rows[row["table_name"]] = {
                    "csv_file": row["csv_file"],
                    "source": row["source"],
                }
        except sqlite3.OperationalError:
            meta_rows = {}

        for table_name, csv_file in TABLE_CSV_MAP.items():
            count_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM {_quote_ident(table_name)}"
            ).fetchone()
            count = int(count_row["cnt"]) if count_row else 0
            total_rows += count

            actual_columns = _get_table_columns(conn, table_name)
            meta = meta_rows.get(table_name, {"csv_file": csv_file, "source": "dummy_fallback"})
            source = "csv" if meta["source"] == "csv" else "dummy_fallback"

            tables_stats[table_name] = {
                "row_count": count,
                "source": source,
                "columns": actual_columns,
                "csv_file": meta["csv_file"],
            }
    finally:
        conn.close()

    return {
        "status": "ok",
        "db_path": str(target),
        "total_rows": total_rows,
        "tables": tables_stats,
    }
