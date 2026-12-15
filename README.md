# ThyoMC Launcher v1.12.0 — CxW X Thyo

**ThyoMC Launcher** adalah launcher Python (Tkinter) untuk Linux **amd64/arm64**,
macOS **Intel x86_64 / Apple Silicon arm64 (M1, M2, dst.)**, dan Windows
**x64 / ARM64** yang memainkan **Minecraft: Rust Edition** dengan branding penuh
**CxW X Thyo**. UI 1.12.0: bersih (sidebar slate lembut, aksen biru indigo,
chip status Minecraft/Java/Resources per OS-arsitektur), font sistem tiap platform.

Dibuka dengan **loading screen** putih — teks biru **CxW X Thyo** di tengah,
**By CoCo X Who?** di bawahnya, lalu progress bar. Di paling atas sidebar kiri ada
**kartu profil**: setelah login tampil avatar (wajah skin Ely.by) dan nama, tombol
**+ Tambah** untuk menambah akun dan **Keluar** untuk logout akun aktif.
Logo (`wallp/logo.png`) adalah ikon semua platform (PNG di Linux, `.icns` di macOS),
banner `wallp/rust.png` berukuran **1920×1080**.

## Fitur

- Tombol utama **Install** → setelah game terpasang berubah menjadi **Play**, dengan
  kartu progres modern (tanpa panel log; detail ke `logs/launcher.log`). Install
  mengunduh **Minecraft: Java Edition 26.3** (dari Mojang, terverifikasi SHA-1
  sesuai `research-lock.json`) dan **Java 25** (JDK Eclipse Temurin untuk
  OS/arsitektur mesinmu — **hanya bila dibutuhkan**: Java 25+ yang sudah ada di
  mesin dipakai ulang tanpa unduhan), lalu menyiapkan resources. **Tanpa ribet,
  tanpa cek akun Microsoft/Ely.by** — Play langsung jalan (offline bila belum
  login; Ely.by opsional untuk nama/skin premium online).
- Sidebar kiri hanya berisi kartu profil (avatar + nama akun aktif) dan dua menu:
  **Minecraft: Rust Edition** dan **Pengaturan**. Di dalam Minecraft: Rust Edition
  ada sub-navbar **Play** (halaman default, dengan chip status runtime) dan
  **Skins** — preview **3D asli** skin Ely.by kamu (model classic/Steve maupun
  slim/Alex sesuai skin, layer kedua jaket/lengan/celana/topi, view
  depan/belakang/kiri/kanan, drag putar + geser + scroll zoom, **Putar
  Otomatis**, 9 animasi, **Simpan PNG 3D**), ganti skin lewat web Ely.by, dan
  custom cape dari file PNG. Di dalam Pengaturan ada sub-navbar **Umum** (lokasi install,
  default `/home/<user>/com.cocoxwho.thyomc`), **Cek Update**, dan **Akun Ely.by**.
- **Akun Ely.by multi-akun**: daftar akun tersimpan (avatar + nama), Pakai untuk
  mengganti akun aktif, Logout per akun, Tambah Akun (dukungan 2FA `password:token`).
  Sesi owner-only (0600), di-refresh otomatis, dan diteruskan ke game lewat session
  file sekali-pakai `user_type: elyby` — persis format yang dibaca game.

## Download (auto-release)

Setiap push ke `main` (dan tag `v*`) membangun semua paket lalu **otomatis membuat
GitHub Release** untuk versi di `launcher.py`: tag `v<VERSION>` dibuat bila belum ada,
release note digenerate dari commit, dan aset berikut terlampir:

- Linux: `cxw-x-thyo-launcher_1.12.0_<arch>.deb` dan portable
  `cxw-x-thyo-launcher-1.12.0-linux-<arch>.zip` (`unzip`, lalu `./cxw-x-thyo-launcher.sh`)
- macOS: `cxw-x-thyo-launcher-1.12.0-macos-<arch>.dmg` (dan `.zip`) berisi
  **ThyoMC Launcher.app** (ikon dari logo.png; butuh
  `brew install python-tk python3-pil`, app tidak ditandatangani —
  pertama kali klik kanan → Open)
- Windows: `cxw-x-thyo-launcher-1.12.0-windows-<arch>-setup.exe` installer
  (per-pengguna, pintasan Start/Desktop + uninstaller; butuh Python 3 +
  Tkinter) dan portable `cxw-x-thyo-launcher-1.12.0-windows-<arch>.zip`
  (`ThyoMC-Launcher.bat`; butuh Python 3 + Tkinter — installer python.org
  menyertakan Tkinter, plus `pip install pillow` bila ada)

Paket-paket ini berisi binary game yang dibangun CI dari source game yang
di-vendor di repo ini, folder [`cxw-x-thyo/`](cxw-x-thyo/README.md) (snapshot
CxW Rust System yang di-rebrand penuh menjadi CxW X Thyo — lihat
[`cxw-x-thyo/UPSTREAM.md`](cxw-x-thyo/UPSTREAM.md)), jadi Install langsung
memasangnya dan Play langsung memainkannya. Install juga mengunduh Minecraft
Java Edition 26.3 + Java 25 (bila perlu) dan menyiapkan resources secara otomatis.

## Jalan dari source

```sh
python3 cxw-x-thyo-launcher/launcher.py
python3 cxw-x-thyo-launcher/launcher.py --whoami       # akun Ely.by aktif (JSON)
python3 cxw-x-thyo-launcher/launcher.py --login-ely    # login Ely.by (headless)
python3 cxw-x-thyo-launcher/launcher.py --check-update # info rilis terbaru (JSON)
```

Detail lengkap ada di [cxw-x-thyo-launcher/README.md](cxw-x-thyo-launcher/README.md).
Workflow: [.github/workflows/cxw-x-thyo-launcher.yml](.github/workflows/cxw-x-thyo-launcher.yml).

---

ThyoMC Launcher oleh CoCo X Who? — game-nya adalah CxW X Thyo (Minecraft: Rust Edition):
binary-nya adalah `cxw-x-thyo` (dan `cxw-x-thyo-prepare`) dari source di folder
`cxw-x-thyo/`. Lisensi: lihat [LICENSE](LICENSE) dan [cxw-x-thyo/UPSTREAM.md](cxw-x-thyo/UPSTREAM.md).
Proyek ini tidak terafiliasi dengan Mojang/Microsoft.
