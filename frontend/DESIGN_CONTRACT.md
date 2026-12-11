# HanTong AI — Frontend Design & Motion Contract

## 1. Brand Identity & Wordmark
- **Logo Resmi**: Versi 7 (`Symmetrical Stone Gate` — gerbang batu simetris dengan jembatan Vermilion & pilar Obsidian) di Navbar, Sidebar `/studio`, `AuthShell`, dan `icon.svg`.
- **Wordmark**: WAJIB hanya bertuliskan `"HanTong"`. DILARANG menambahkan pil atau badge embel-embel seperti `"STUDIO"`, `"AI"`, atau `"APP"` di sebelah logo di halaman mana pun.

## 2. Dual Theme & Color Philosophy
- Setiap komponen wajib mendukung **Warm Paper / Ivory** (`light`) dan **Layered Obsidian** (`dark`).
- Aksen **Vermilion** dipakai untuk highlight, indikator aktif, dan transisi hover — DILARANG memblok tombol utama secara kasar dengan warna merah solid pada kondisi diam (`idle`).

## 3. Geometry, Radius & Navbar Parity
- **Token Radius Terkunci**:
  - `rounded-2xl` (`16px`): Kartu utama, `SpotlightBentoGrid`, kartu Hero Showcase, Final CTA Banner, kartu form & showcase `/login` dan `/register`, serta panel utama modul `/studio`.
  - `rounded-xl` (`12px`): Seluruh tombol, `input`/`select`/`textarea`, kontrol segmen (`.studio-segmented`), item sidebar, dan seluruh klaster tombol Navbar kanan.
  - `rounded-lg` (`8px`): Chip/tag fungsional berukuran kecil.
- **Unified Hairline Bento**: Gunakan hairline grid tanpa nested double-border agar tetap bersih dan tidak kaku seperti kartu Bootstrap generik.
- **Navbar Height & Shape Parity**: Seluruh kontrol di sisi kanan Navbar WAJIB memiliki tinggi identik `h-9` (`36px`) dan radius seragam `rounded-xl`:
  - `ThemeToggle`: `h-9 w-9 rounded-xl`
  - `Masuk`: `h-9 px-3.5 rounded-xl`
  - `Buka Studio`: `h-9 px-4 rounded-xl`
- **Navbar Seamless**: Transparan penuh (`bg-transparent`) di puncak halaman, NOL `border-b` atau garis pemisah horizontal baik di Light Mode maupun Dark Mode.
- **Skala Tinggi & Radius Terkunci `/studio`**:
  - `h-11` (`44px`): `input`, `select`, `.studio-search-shell`, tombol submit form (`StatefulActionButton` `md`/`lg`), dan item navigasi sidebar `/studio`.
  - `h-9` (`36px`): kontrol utilitas/ikon (`ThemeToggle`, `Pin`, `Logout`, `Avatar`, `PinyinToggle`, `Salin`, toggle pantangan) dan item dalam `StudioSegmentedControl` dengan radius konsentris `rounded-[9px]` di dalam wrapper `rounded-xl p-[3px]` ber-border `1px` sehingga tinggi total luar tepat `44px` (`h-11`).

## 4. Component Interaction Contracts
- **Primary CTA (`InteractiveHoverButton` — 21st.dev Standard)**:
  - **Idle (Adaptif Kontras Terbalik)**:
    - Light Mode: permukaan Obsidian gelap + teks putih + titik Vermilion kecil.
    - Dark Mode: permukaan Putih terang (`#FAF9F6` / putih bersih) + teks hitam + titik Vermilion kecil.
  - **Hover**: Titik Vermilion mengembang mulus via GPU `transform: scale` (`transition-transform duration-300`, DILARANG `transition-all`) memenuhi tombol menjadi Vermilion + teks putih + panah kanan. DILARANG mengubahnya menjadi pergantian warna background instan.
- **Primary Submit `/studio` (`StatefulActionButton variant="primary"`)**:
  - **Idle**: Monokrom kontras terbalik (Light: `#141413` teks `#FAF9F6`; Dark: `#FAF9F6` teks `#141413`), hover halus ke Vermilion (`var(--accent)`) teks putih, dan `disabled` `opacity-45`.
- **Focus Ring & Reusable Primitives `/studio`**:
  - Focus ring seragam di semua kontrol `/studio` (`0 0 0 3px var(--accent-soft)` untuk input/select/search-shell; `focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40` untuk tombol) serta penggunaan reusable primitives di `StudioControls.tsx` (`StudioSegmentedControl`, `StudioPresetStrip`, `StudioEmptyState`, `InspectHanziButton`).
- **Liquid Glass Buttons (Pasangan Tombol Bawah Hero)**:
  - DILARANG memakai border putih solid `1px` yang kaku.
  - Wajib memakai frosted glass tipis (`backdrop-blur-md`), latar transparan lembut, border hairline sangat halus, dan kilau specular lembut di tepi atas (`inset` shadow).
  - Tombol berpasangan wajib berbagi fisika hover yang 100% seragam (elevasi halus `-1px`, permukaan kaca sedikit lebih cerah, gerak ikon konsisten). DILARANG membuat satu tombol berubah merah penuh sementara tombol pasangannya hanya berubah warna teks.
- **Auth Shell (`/login` & `/register`)**:
  - Lapisan `FluidAuroraCanvas` + grid wajib `fixed inset-0` full-bleed 100% merata dari kiri ke kanan (DILARANG memasang scrim gelap/terang pemotong sisi kanan). Kartu form `rounded-2xl` mengambang dengan permukaan kaca translucent di atasnya.

## 5. Hero Optical Layout & Scroll Architecture
- **Posisi Optik Judul**: Blok H1 (`"HanTong Interactive Studio"`) dan subjudul harus memiliki top breathing room lega dari Navbar dan duduk lebih dekat secara proporsional ke Kartu Fokus 1 (`怎么办`).
- **Kaligrafi Latar (`汉通`)**: Opacity dijaga pada rentang `0.10–0.13` agar hadir jelas sebagai aksen arsitektural, bukan terlalu redup seperti noda layar.
- **Alur Ekspansi Hero (Terkunci)**:
  - `progress = 0`: HANYA tampil 1 kartu fokus utama (`怎么办`) terpusat rapi tanpa ruang putih kosong; latar aurora memenuhi 100% tinggi & lebar window tanpa potongan gelap di bawah.
  - `progress 0 -> 1` (`0%..76%` sticky track): Kartu 1 bergeser ke kiri-atas, bingkai window menyelimuti, lalu Kartu 2 (kanan) dan Kartu 3 (bawah kiri) muncul mulus.
  - `76%..100%` track + breathing spacer (`pt-28 md:pt-40`): Zona jeda tenang agar animasi Hero berhenti 100% total sebelum Bento Grid masuk viewport.

## 6. 60 FPS Performance & Motion Guardrails (Larangan Keras)
- **DILARANG KERAS**:
  1. Memakai `transition-all` atau `transition: all` di CSS maupun Tailwind.
  2. Menganimasikan `filter: blur(...)` di Framer Motion atau CSS pada `<canvas>`.
  3. Memakai `e.preventDefault()` pada event `wheel` atau `touchmove` di Landing Page (wajib Native Sticky Scroll pasif).
  4. Menganimasikan `marginLeft`, `width`, atau `height` saat scroll pada Landing Page.
  5. Menggunakan Framer Motion `useScroll` + `useSpring` per-piksel pada Bento Grid atau memasang `mask-image` di atas `<canvas>`.
- **SISTEM YANG WAJIB DIPERTAHANKAN UTUH**:
  - `PageMorphStage` (tersedot `180ms` -> dimuntahkan keluar `280ms`) sinkron 1:1 dengan `TopProgressBar` (`exiting` `72%` -> `entering` `100%`, background fetch awal memakai `silent: true`).
  - Circular Ripple Dark↔Light (`data-vt="theme"` dengan freeze transisi CSS sementara & redraw canvas sinkron).
  - `ScrollLinkedReveal` berbasis `IntersectionObserver` (default `bottomMargin="-52%"`, keluar cepat `150ms`/`170ms`, 0 scroll listener JS).
  - `FluidAuroraCanvas` (`30 FPS` cap + true `cancelAnimationFrame` saat scroll, offscreen, atau tab hidden).
  - Static import 6 tab `/studio` dengan header modul & konten menyatu di dalam `AnimatePresence`.
  - **Synchronized Push-Layout Sidebar `/studio`**: Sidebar desktop (`76px` collapsed ↔ `264px` expanded) dan wrapper konten utama `<main>` (`lg:pl-[76px]` ↔ `lg:pl-[264px]`) WAJIB selalu membesar dan mengecil secara serempak mengikuti `isExpanded` (`isPinned || isHovered`) dengan kurva & durasi transisi identik (`260ms cubic-bezier(0.22, 1, 0.36, 1)`). Tetap dilarang menggunakan `transition-all` — hanya menganimasikan properti spesifik (`width` pada `<aside>` dan `padding-left` pada wrapper `<main>`).

## 7. Anti-AI-Slop Standard (Information Hygiene)
- Setiap teks, badge, atau label di layar wajib membantu aksi pengguna secara langsung.
- DILARANG menaruh pil kosmetik atau jargon arsitektur internal di UI, termasuk: badge status simulasi tidak berguna pada mockup Hero (mis. `"HSK 3 · Mode Ujian · Pinyin OFF"`), jargon teknis backend/DB (`"SQLite 20.512+ Baris"`, `"Zero-Chat Agentic Workspace"`, `"Strict Domain Guardrail"`, `"DATA TERVERIFIKASI SQLITE vs ANALISIS AGEN"`, `"USER DB"`), dan label filler berlebihan di modul.
- Sebelum menghapus label di modul aktif `/studio`, wajib audit daftar label dulu agar kontrol fungsional penting tidak ikut terhapus.

## 8. Aturan Eksekusi & Verifikasi
- Setiap perubahan UI/UX di `frontend/` wajib merujuk dan mematuhi kontrak ini.
- Kerjakan perubahan per fase terfokus (jangan mencampur banyak perubahan tak terkait dalam satu eksekusi).
- Setelah mengubah kode di `frontend/`, wajib lolos `npx tsc --noEmit` (0 error) dan `npm run build` sukses.
