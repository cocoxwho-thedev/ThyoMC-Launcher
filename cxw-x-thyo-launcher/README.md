# ThyoMC Launcher v1.0.0 — CxW X Thyo

Launcher Linux (Python/Tkinter) bernama **ThyoMC Launcher** untuk **Minecraft: Rust Edition**
yang full-branded **CxW X Thyo**. Tampilannya mengikuti mockup: sidebar biru muda dengan
`wallp/logo.png`, banner `wallp/rust.png` (gambar 1920×1080, tampil penuh 16:9),
judul "Minecraft: Rust Edition", tombol utama biru besar, dan tombol "Buka Folder".

Tombol utama pertama kali bertuliskan **Install**. Setelah game terpasang tombol itu
berubah menjadi **Play**.

Di sidebar kiri, di bawah item Minecraft: Rust Edition, ada:

- **Pengaturan** — atur **lokasi install** (folder pemilih + simpan; default
  `/home/<user>/com.cocoxwho.thyomc`). Pilihan disimpan di
  `~/.config/cxw-x-thyo/settings.json`.
- **Cek Update** — memeriksa rilis terbaru `cocoxwho-thedev/ThyoMC-Launcher` di GitHub
  dan memberi tahu bila ada versi lebih baru dari v1.0.0.
- **Akun Ely.by** — kartu profil di paling atas sidebar: setelah login tampil avatar
  (wajah skin Ely.by, fallback inisial) + nama, tombol **+ Tambah** dan **Keluar**.
  Halaman Akun Ely.by adalah pengelola multi-akun: daftar akun tersimpan dengan avatar
  dan nama, **Pakai** untuk mengganti akun aktif, **Logout** per akun, dan formulir
  **Tambah Akun** (dukung format 2FA `password:token`). Sesi disimpan owner-only (0600)
  dan di-refresh otomatis saat Play; token diteruskan ke game lewat session file
  sekali-pakai (`user_type: elyby`) — persis format yang dibaca game. Play tanpa login
  tetap bisa (offline), launcher menawarkannya lewat dialog dulu.
  Headless: `--login-ely` / `--logout` / `--whoami`.

Saat dibuka, launcher menampilkan loading screen putih: teks biru **CxW X Thyo** di
tengah, **By CoCo X Who?** di bawahnya, dan progress bar.

## Pakai

### Dari paket `.deb` (amd64 / arm64)

```sh
sudo apt install ./cxw-x-thyo-launcher_1.0.0_amd64.deb   # atau _arm64.deb
```

Lalu buka **ThyoMC Launcher** dari menu aplikasi. Paket memasang launcher di
`/usr/lib/cxw-x-thyo/`, perintah `cxw-x-thyo-launcher`, entri desktop, dan ikon.

### Portable `.zip` (amd64 / arm64)

```sh
unzip cxw-x-thyo-launcher-1.0.0-linux-amd64.zip
cd cxw-x-thyo-launcher-1.0.0-linux-amd64
sudo apt install python3 python3-tk python3-pil   # sesuaikan dengan distro-mu
./cxw-x-thyo-launcher.sh
./install-desktop.sh                              # opsional: pintasan menu aplikasi
```

### macOS (Intel x86_64 dan Apple Silicon arm64)

Paket `cxw-x-thyo-launcher-1.0.0-macos-<arch>.zip` berisi **ThyoMC Launcher.app**
(ikonnya digenerate dari `wallp/logo.png` menjadi `.icns`) plus layout portable biasa:

```sh
unzip cxw-x-thyo-launcher-1.0.0-macos-arm64.zip   # atau -x86_64 untuk Intel
brew install python-tk python3-pil
open "ThyoMC Launcher.app"        # atau jalankan ./cxw-x-thyo-launcher.sh
```

App tidak ditandatangani developer-id, jadi macOS mungkin meminta klik kanan → Open
sekali (atau `xattr -dr com.apple.quarantine "ThyoMC Launcher.app"`).

### Dari source

```sh
python3 cxw-x-thyo-launcher/launcher.py
```

## Install & Play

- **Install** memasang game ke lokasi install (default
  `/home/<user>/com.cocoxwho.thyomc`, bisa diubah di Pengaturan; `game/`, `resources/`,
  `instance/` untuk saves/options, `state.json`). Binary yang dipasang dicari berurutan:
  1. env `CXW_X_THYO_GAME_BIN` (+ `CXW_X_THYO_PREPARE_BIN`),
  2. binary yang ikut dalam paket (`game/cxw-rust-system` di samping launcher),
  3. build lokal di checkout (`target/release/`),
  4. unduhan dari `CXW_X_THYO_GAME_URL` (template `{arch}`, `{deb_arch}`, `{version}`),
  5. `cargo build --release -p cxw-rust-game` dari checkout.
- **Play** menjalankan game dengan `--resources <resources> --game-dir <instance>`.
  Resources belum ada? Play menjalankannya lewat prepare tool game, yang mengambil
  asset dari **Minecraft Java Edition 26.3 milikmu sendiri** (sudah dimainkan sekali
  dari launcher resmi) dan butuh **Java 25**. Paket ini tidak membawa file Mojang —
  sama seperti cara game ini selalu bekerja.

Nama file binary internal tetap `cxw-rust-system` karena itulah nama yang di-build
workspace; instalasi juga membuat link `cxw-x-thyo` di sampingnya dan tombol Play
menjalankan game lewat link itulah. Launcher-nya sendiri tetap bernama
**ThyoMC Launcher**, dan gamenya full-branded **CxW X Thyo**.

### Headless / script

```sh
python3 launcher.py --check                     # JSON: installed? tombol Install/Play?
python3 launcher.py --install                   # install tanpa jendela
python3 launcher.py --play -- --creative        # argumen setelah -- diteruskan ke game
python3 launcher.py --print-launch-command      # JSON perintah Play, tanpa menjalankan
python3 launcher.py --version                   # ThyoMC Launcher 1.0.0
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

# dengan binary asli ikut di dalam paket (disarankan untuk rilis):
python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch amd64 \
    --game-bin target/release/cxw-rust-system \
    --prepare-bin target/release/cxw-rust-prepare

# macOS (Intel x86_64 / Apple Silicon arm64): .app di dalam .zip
python3 cxw-x-thyo-launcher/packaging/build_packages.py --os macos --arch arm64 \
    --game-bin target/release/cxw-rust-system \
    --prepare-bin target/release/cxw-rust-prepare
```

Hasilnya di `cxw-x-thyo-launcher/dist/`. Builder `.deb` murni Python (format `ar` +
`data.tar.gz`/`control.tar.gz`), jadi tidak butuh `dpkg-deb`. Bila `--game-bin` adalah
binary ELF, arsitekturnya diverifikasi terhadap `--arch`.

Workflow `.github/workflows/cxw-x-thyo-launcher.yml` melakukan hal yang sama di runner
per-OS/per-arsitektur (Linux amd64+arm64, macOS Intel x86_64 + Apple Silicon arm64):
ia checkout source game dari `cocoxwho-thedev/CxW-Rust-System`, build game + prepare
di sana, lalu buat `.deb` + portable `.zip` Linux dan `.zip` macOS berisi `.app` (dari repo
ThyoMC-Launcher ini) yang berisi binary tersebut, dan mengunggahnya sebagai artifact.
Lalu job release **otomatis membuat GitHub Release** untuk versi di `launcher.py`:
tag `v<VERSION>` dibuat bila belum ada (push ke `main` pun cukup), release note
digenerate otomatis dari commit, dan semua paket (`.deb`, portable `.zip` Linux,
`.zip` macOS berisi `.app`, plus `SHA256SUMS-launcher.txt`) terlampir di sana.

## Ketergantungan

Di mesin Linux pemain: `python3` (>= 3.10), `python3-tk`, `python3-pil` (opsional tapi
disarankan — tanpa itu banner tetap tampil via fallback Tk), `xdg-utils` (tombol
"Buka Folder"), `libasound2t64`/`libasound2` + `libudev1` + `libvulkan1` (library runtime
game; paket `.deb` memasangnya otomatis lewat `Depends`), plus kebutuhan game itu sendiri
(GPU/Vulkan, Java 25 saat pertama Play).

Proses Install/Play ditampilkan sebagai kartu progres modern (langkah berjalan +
progress bar + persen) tanpa panel log; detail tulisan prosesnya tetap disimpan di
`logs/launcher.log` pada folder install.
