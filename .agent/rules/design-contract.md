---
trigger: always_on
---

# HanTong AI — Workspace Frontend Design Rule

Sebelum merencanakan, mengedit, atau membuat file apa pun di dalam folder `frontend/`:
1. WAJIB membaca dan mematuhi penuh `frontend/DESIGN_CONTRACT.md` sebagai Single Source of Truth.
2. DILARANG melanggar larangan keras performa (Section 6 — termasuk larangan `transition-all` dan kewajiban Synchronized Push-Layout `/studio` mengikuti `isExpanded` dengan `260ms cubic-bezier(0.22, 1, 0.36, 1)` pada `<aside>` & wrapper `<main>`), merusak paritas ukuran/radius (Section 3), mengubah mekanisme hover 21st.dev `InteractiveHoverButton` (Section 4), menambahkan pil `STUDIO` di samping logo `HanTong` (Section 1), atau menambahkan badge/jargon AI slop baru (Section 7).
3. HANYA sentuh file sesuai cakupan fase yang diminta user. Dilarang menyentuh `backend/`, `data/`, `notebooks_visdat/`, atau `tests/` saat mengerjakan tugas frontend.
4. Setelah setiap perubahan kode di `frontend/`, wajib jalankan `npx tsc --noEmit` dan `npm run build` di folder `frontend/` serta laporkan hasilnya.
