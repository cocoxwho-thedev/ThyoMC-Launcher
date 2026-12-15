# ThyoMC Launcher v1.12.0 — CxW X Thyo

Launcher (Python/Tkinter) bernama **ThyoMC Launcher** untuk **Minecraft: Rust Edition**
yang full-branded **CxW X Thyo**, untuk Linux (amd64/arm64), macOS (Intel/Apple
Silicon), dan Windows (x64/ARM64). Tampilannya mengikuti mockup: sidebar biru muda dengan
`wallp/logo.png`, banner `wallp/rust.png` (gambar 1920×1080, tampil penuh 16:9),
judul "Minecraft: Rust Edition", tombol utama biru besar, dan tombol "Buka Folder".

Tombol utama pertama kali bertuliskan **Install**. Setelah game terpasang tombol itu
berubah menjadi **Play**.

Sidebar kiri hanya berisi **kartu profil** di paling atas dan dua menu:
**Minecraft: Rust Edition** dan **Pengaturan**. Masing-masing halaman punya
sub-navbar sendiri:

- Di **Minecraft: Rust Edition**: **Play** (halaman default — banner, status,
  tombol Install/Play) dan **Skins**.
  - **Skins** menampilkan model **3D sungguhan** skin Ely.by akun aktif
    (model **classic/Steve** atau **slim/Alex** sesuai metadata skin, termasuk
    layer kedua — topi, jaket, lengan, celana — seperti di game):
    view **Depan/Belakang/Kiri/Kanan**, putar dengan drag kiri, geser dengan
    drag kanan, zoom dengan scroll, klik dua kali untuk reset tampilan,
    **Putar Otomatis**, dan **Simpan PNG 3D…** untuk menyimpan preview.
    Tombol **Gerakan** menyalakan animasi dan
    menu di sampingnya memilih macamnya (Diam, Berjalan, Berlari, Melompat,
    Jongkok, Melambai, Serang, Makan, Berenang). Ganti skin harus dari
    **website Ely.by** (ada tombol pembuka webnya); **custom cape** bisa
    dipasang dari file gambar PNG — cape lokal itu dipakai game (env
    `CXW_X_THYO_OFFLINE_CAPE`) bila profil Ely.by tidak punya cape sendiri,
    dan bisa dihapus lagi kapan saja.
- Di **Pengaturan**: **Umum**, **Cek Pembaruan**, dan **Akun Ely.by**.
  - **Umum** — atur **lokasi install** (folder pemilih + simpan; default
    `/home/<user>/com.cocoxwho.thyomc`). Pilihan disimpan di
    `~/.config/cxw-x-thyo/settings.json` (Windows: `%APPDATA%\CxW X Thyo\settings.json`).
  - **Cek Pembaruan** — memeriksa rilis terbaru `cocoxwho-thedev/ThyoMC-Launcher`
    di GitHub dan memberi tahu bila ada versi lebih baru dari v1.12.0.
  - **Akun Ely.by** — pengelola multi-akun: daftar akun tersimpan dengan avatar
    dan nama, **Pakai** untuk mengganti akun aktif, **Logout** per akun, dan
    formulir **Tambah Akun** (dukung format 2FA `password:token`). Sesi disimpan
    owner-only (0600) dan di-refresh otomatis saat Play; token diteruskan ke game
    lewat session file sekali-pakai (`user_type: elyby`) — persis format yang
    dibaca game. **Play tidak pernah meminta login apa pun** (1.12.0): tanpa
    sesi Ely.by game langsung main offline; login hanya opsional untuk
    nama/skin premium di server online. Headless: `--login-ely` / `--logout` / `--whoami`.

Kartu profil di atas sidebar menampilkan avatar (wajah skin Ely.by, fallback
inisial) + nama akun aktif — klik kartunya membuka Pengaturan → Akun Ely.by;
tombol **+ Tambah** membuka halaman yang sama dan **Keluar** meng-logout akun aktif.

Saat dibuka, launcher menampilkan loading screen putih: teks biru **CxW X Thyo** di
tengah, **By CoCo X Who?** di bawahnya, dan progress bar.

## Pakai

### Dari paket `.deb` (amd64 / arm64)

```sh
sudo apt install ./cxw-x-thyo-launcher_1.12.0_amd64.deb   # atau _arm64.deb
```

Lalu buka **ThyoMC Launcher** dari menu aplikasi. Paket memasang launcher di
`/usr/lib/cxw-x-thyo/`, perintah `cxw-x-thyo-launcher`, entri desktop, dan ikon.

### Portable `.zip` (amd64 / arm64)

```sh
unzip cxw-x-thyo-launcher-1.12.0-linux-amd64.zip
cd cxw-x-thyo-launcher-1.12.0-linux-amd64
sudo apt install python3 python3-tk python3-pil   # sesuaikan dengan distro-mu
./cxw-x-thyo-launcher.sh
./install-desktop.sh                              # opsional: pintasan menu aplikasi
```

### macOS (Intel x86_64 dan Apple Silicon arm64)

Paket `cxw-x-thyo-launcher-1.12.0-macos-<arch>.dmg` (dan `.zip`) berisi
**ThyoMC Launcher.app** (ikonnya digenerate dari `wallp/logo.png` menjadi
`.icns`, di `.zip` plus layout portable biasa). Buka `.dmg`-nya lalu seret
**ThyoMC Launcher.app** ke Applications, atau:

```sh
unzip cxw-x-thyo-launcher-1.12.0-macos-arm64.zip   # atau -x86_64 untuk Intel
brew install python-tk python3-pil
open "ThyoMC Launcher.app"        # atau jalankan ./cxw-x-thyo-launcher.sh
```

App tidak ditandatangani developer-id, jadi macOS mungkin meminta klik kanan → Open
sekali (atau `xattr -dr com.apple.quarantine "ThyoMC Launcher.app"`).

### Windows (x64 / ARM64)

Installer `cxw-x-thyo-launcher-1.12.0-windows-<arch>-setup.exe` memasang
launcher per-pengguna (tanpa admin) ke
`%LOCALAPPDATA%\Programs\ThyoMC Launcher` dengan pintasan menu Start,
pintasan desktop opsional, ikon, dan uninstaller. Atau pakai paket
portable `cxw-x-thyo-launcher-1.12.0-windows-<arch>.zip` yang berisi
`launcher.py`, `ThyoMC-Launcher.bat`, `assets/` (logo + banner), README,
dan binary game Windows (`game/cxw-x-thyo.exe`) bila dibangun: ekstrak
zip, klik dua kali `ThyoMC-Launcher.bat`. Butuh Python 3 dengan Tkinter (installer python.org
menyertakan Tkinter; aktifkan opsi tcl/tk) dan Pillow bila ada
(`pip install pillow`). Binary game di Windows bernama `.exe`
(`cxw-x-thyo.exe` / `cxw-x-thyo-prepare.exe`) — dari paket rilis, dari
`CXW_X_THYO_GAME_BIN`, atau build cargo dari checkout; runtime Minecraft
26.3 + Java 25 diunduh otomatis sama seperti di Linux/macOS.

### Dari source

```sh
python3 cxw-x-thyo-launcher/launcher.py
```

## Install & Play

- **“Ruang disk penuh” / `No space left on device` saat Install**: itu
  berarti drive tempat lokasi install berada (default
  `%USERPROFILE%\com.cocoxwho.thyomc` di Windows, `~/com.cocoxwho.thyomc`
  di Linux/macOS) kehabisan ruang saat file runtime ditulis — bukan
  masalah koneksi. Kosongkan ruang di drive tersebut, atau pindah
  **Lokasi install** di Pengaturan ke drive/folder lain yang masih
  kosong, lalu coba Install lagi. Mulai dari versi ini launcher
  memeriksa sisa ruang sebelum mengunduh dan menampilkan pesan yang
  benar; file yang sudah terunduh dan terverifikasi dipakai ulang.
- **Install** memasang game ke lokasi install (default
  `/home/<user>/com.cocoxwho.thyomc`, bisa diubah di Pengaturan; `game/`, `minecraft/`,
  `runtime/`, `resources/`, `instance/` untuk saves/options, `state.json`), lalu
  mengunduh runtime yang dibutuhkan Play — **tanpa perlu launcher resmi**:
  1. Binary game dicari berurutan: env `CXW_X_THYO_GAME_BIN`
     (+ `CXW_X_THYO_PREPARE_BIN`), binary dalam paket (`game/cxw-x-thyo`),
     build lokal di checkout (`cxw-x-thyo/target/release/`), `cargo build`
     dari source di `cxw-x-thyo/` bila cargo tersedia, lalu unduhan otomatis
     paket rilis terbaru dari repo ini (yang membundel binary yang sama;
     `CXW_X_THYO_GAME_URL` menimpa URL unduhannya bila diset). Install tidak
     pernah meminta user memasukkan URL.
     Instalasi juga menyalin payload prepare di samping binary:
     `research-lock.json`, sources parity `mods/cxw-x-thyo/…`, dan bundle
     `exporters/` precompiled bila ada.
  2. **Minecraft: Java Edition 26.3** diunduh dari CDN publik Mojang ke
     `minecraft/` dengan layout launcher resmi (`versions/26.3/`, `libraries/`,
     `assets/`). Version JSON yang dipakai adalah file pinned di
     `research-lock.json` (SHA-1 terverifikasi); client/server jar, semua
     library untuk OS ini, asset index + semua asset object juga terverifikasi
     SHA-1. File yang sudah benar tidak diunduh ulang (bisa dilanjut).
  3. **Java 25 — hanya bila dibutuhkan.** Bila mesinmu sudah punya Java
     25+ (folder terkelola, `CXW_X_THYO_JAVA_HOME`, `JAVA_HOME`, atau `java`
     di PATH), itu dipakai langsung tanpa unduhan. Selain itu **Eclipse
     Temurin JDK 25** untuk OS/arsitektur mesin ini diunduh dari Adoptium ke
     `runtime/jdk-25/` (SHA-256 terverifikasi; `.tar.gz` di Linux/macOS,
     `.zip` di Windows; x64 atau aarch64/ARM64 sesuai mesin — khusus Windows
     ARM64, Adoptium belum menerbitkan build ARM64 sehingga dipakai build
     x64 lewat emulasi ARM64 Windows dan launcher memberi tahu alasannya).
     JDK — bukan
     JRE — karena exporter di-compile dengan `javac` saat prepare pertama
     bila bundle-nya tidak ikut. Tidak ada pemeriksaan akun Microsoft/Ely.by
     di langkah mana pun: unduhan Mojang dari CDN publik, Play langsung jalan.
  4. Prepare tool game dijalankan (`--prepare --complete --minecraft-dir …
     --server-jar … --java-home …`) sehingga resources langsung siap.
  Unduhan sekali ini berukuran ~800 MB; `CXW_X_THYO_SKIP_RUNTIME=1` melewati
  langkah 2–4 (install binary saja, untuk test/CI).
- **Play** menjalankan game dengan `--resources <resources> --game-dir <instance>`.
  Resources/runtime belum lengkap? Play melengkapinya otomatis dengan cara yang
  sama seperti Install. **Tanpa cek/login akun Microsoft maupun Ely.by** —
  tanpa sesi Ely.by tersimpan, Play langsung main offline. File Mojang tidak
  ikut dalam paket, melainkan diunduh launcher saat Install/Play pertama.

Binary hasil build bernama `cxw-x-thyo` dan `cxw-x-thyo-prepare` (source-nya di
folder `cxw-x-thyo/` repo ini, full-branded CxW X Thyo). Launcher-nya sendiri tetap
bernama **ThyoMC Launcher**, dan gamenya full-branded **CxW X Thyo**.

### Headless / script

```sh
python3 launcher.py --check                     # JSON: installed? tombol Install/Play?
python3 launcher.py --install                   # install tanpa jendela
python3 launcher.py --play -- --creative        # argumen setelah -- diteruskan ke game
python3 launcher.py --print-launch-command      # JSON perintah Play, tanpa menjalankan
python3 launcher.py --version                   # ThyoMC Launcher 1.12.0
python3 launcher.py --check-update              # JSON info rilis terbaru di GitHub
python3 launcher.py --login-ely --username NAME # login Ely.by (password disembunyikan)
python3 launcher.py --whoami                    # status login Ely.by (JSON, tanpa token)
python3 launcher.py --logout                    # hapus sesi Ely.by
```

`CXW_X_THYO_HOME` mengubah folder instalasi (dipakai test agar tidak menyentuh home asli).
`CXW_X_THYO_RESOURCES` memaksa folder resources tertentu.

## Build paket

```sh
# launcher saja (Install di mesin target memakai URL/env/cargo):
python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch amd64
python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch arm64

# dengan binary asli ikut di dalam paket (disarankan untuk rilis).
# Biner di-build dari source vendor di cxw-x-thyo/:
#   (cd cxw-x-thyo && cargo build --locked --release \
#       -p cxw-x-thyo-game --bin cxw-x-thyo \
#       -p cxw-x-thyo-prepare --bin cxw-x-thyo-prepare)
python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch amd64 \
    --game-bin cxw-x-thyo/target/release/cxw-x-thyo \
    --prepare-bin cxw-x-thyo/target/release/cxw-x-thyo-prepare

# macOS (Intel x86_64 / Apple Silicon arm64): .app di dalam .zip
python3 cxw-x-thyo-launcher/packaging/build_packages.py --os macos --arch arm64 \
    --game-bin cxw-x-thyo/target/release/cxw-x-thyo \
    --prepare-bin cxw-x-thyo/target/release/cxw-x-thyo-prepare

# Windows (x64 / ARM64): portable .zip dengan .bat (+ game .exe bila dibangun)
python cxw-x-thyo-launcher/packaging/build_packages.py --os windows --arch x86_64 \
    --game-bin cxw-x-thyo/target/release/cxw-x-thyo.exe \
    --prepare-bin cxw-x-thyo/target/release/cxw-x-thyo-prepare.exe
```

Hasilnya di `cxw-x-thyo-launcher/dist/`. Builder `.deb` murni Python (format `ar` +
`data.tar.gz`/`control.tar.gz`), jadi tidak butuh `dpkg-deb`. Bila `--game-bin` adalah
binary ELF, arsitekturnya diverifikasi terhadap `--arch`.

Workflow `.github/workflows/cxw-x-thyo-launcher.yml` melakukan hal yang sama di runner
per-OS/per-arsitektur (Linux amd64+arm64, macOS Intel x86_64 + Apple Silicon arm64,
Windows x86_64 + arm64):
ia build game + prepare dari source vendor `cxw-x-thyo/` di repo ini, lalu buat
`.deb` + portable `.zip` Linux, `.zip` macOS berisi `.app`, dan `.zip` Windows berisi binary
tersebut (plus payload prepare: `research-lock.json`, sources parity di `mods/`),
dan mengunggahnya sebagai artifact.
Lalu job release **otomatis membuat GitHub Release** untuk versi di `launcher.py`:
tag `v<VERSION>` dibuat bila belum ada (push ke `main` pun cukup), release note
digenerate otomatis dari commit, dan semua paket (`.deb`, portable `.zip` Linux,
`.zip` macOS berisi `.app`, `.zip` Windows, plus `SHA256SUMS-launcher.txt`) terlampir di sana.

## Ketergantungan

Di mesin Linux pemain: `python3` (>= 3.10), `python3-tk`, `python3-pil` (opsional tapi
disarankan untuk banner/avatar/preview skin yang tajam — paket Debian
`python3-pil.imagetk` tidak diperlukan; tanpa Pillow GUI tetap jalan dengan
fallback), `xdg-utils` (tombol
"Buka Folder"), `libasound2t64`/`libasound2` + `libudev1` + `libvulkan1` (library runtime
game; paket `.deb` memasangnya otomatis lewat `Depends`), plus kebutuhan game itu sendiri
(GPU/Vulkan). Di Windows: Python 3 + Tkinter (+ Pillow opsional). Java tidak perlu
dipasang manual: Install memakai Java 25+ yang sudah ada di mesin bila tersedia
(`CXW_X_THYO_JAVA_HOME` / `JAVA_HOME` / PATH), atau mengunduh JDK 25 terkelola
untuk OS/arsitektur mesinmu, dan Minecraft 26.3 diunduh dari Mojang saat
Install pertama (±800 MB, sekali saja).

Proses Install/Play ditampilkan sebagai kartu progres modern (langkah berjalan +
progress bar + persen) tanpa panel log; detail tulisan prosesnya tetap disimpan di
`logs/launcher.log` pada folder install.
