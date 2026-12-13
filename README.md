# ThyoMC Launcher v1.0.0 — CxW X Thyo

**ThyoMC Launcher** adalah launcher Python (Tkinter) untuk Linux **amd64/arm64** dan
macOS **Intel x86_64 / Apple Silicon arm64 (M1, M2, dst.)** yang memainkan
**Minecraft: Rust Edition** dengan branding penuh **CxW X Thyo** — dari nama di jendela,
User-Agent, sesi akun, sampai metadata paket.

Layaknya app modern, launcher dibuka dengan **loading screen**: background putih,
teks biru **CxW X Thyo** di tengah, **By CoCo X Who?** di bawahnya, lalu progress bar.
Logo (`wallp/logo.png`) dipakai sebagai ikon di semua platform — file `.png` di Linux,
`.icns` yang digenerate darinya di macOS. Banner `wallp/rust.png` berukuran **1920×1080**.

## Fitur

- Tombol utama **Install** → setelah game terpasang berubah menjadi **Play**, dengan
  kartu progres modern (tanpa panel log; detail ke `logs/launcher.log`).
- Sidebar kiri: **Minecraft: Rust Edition**, **Pengaturan**, **Cek Update**, **Login Ely.by**.
- **Pengaturan** mengatur lokasi install — default `/home/<user>/com.cocoxwho.thyomc`
  (`~/com.cocoxwho.thyomc` di macOS), bisa diganti dan disimpan.
- **Login Ely.by**: masuk dengan akun Ely.by CxW X Thyo (dukungan 2FA `password:token`).
  Sesi disimpan owner-only dan di-refresh otomatis; saat Play token diteruskan ke game
  lewat session file sekali-pakai format `user_type: elyby` — persis yang dibaca game.
  Play tanpa login tetap bisa offline (launcher menawarkan lewat dialog).
- **Cek Update** memeriksa rilis terbaru repo ini di GitHub.

## Download

Release menawarkan, per OS/arsitektur:

- Linux: `cxw-x-thyo-launcher_1.0.0_<arch>.deb` (`sudo apt install` — Depends memasang
  library runtime game) dan `cxw-x-thyo-launcher-1.0.0-linux-<arch>.tar.gz` (portable,
  `./cxw-x-thyo-launcher.sh`).
- macOS: `cxw-x-thyo-launcher-1.0.0-macos-<arch>.tar.gz` berisi **ThyoMC Launcher.app**
  (ikon dari logo.png) + layout portable. Butuh `brew install python-tk python3-pil`;
  app tidak ditandatangani, jadi pertama kali klik kanan → Open.

Paket-paket ini berisi binary game yang dibangun CI dari source
[`cocoxwho-thedev/CxW-Rust-System`](https://github.com/cocoxwho-thedev/CxW-Rust-System),
jadi Install langsung memasangnya dan Play langsung memainkannya.

Saat pertama kali Play, launcher menyiapkan resources dari Minecraft Java Edition 26.3
milikmu sendiri (dimainkan sekali dari launcher resmi) dengan Java 25 — tidak ada file
Mojang di dalam paket ini.

## Jalan dari source

```sh
python3 cxw-x-thyo-launcher/launcher.py
python3 cxw-x-thyo-launcher/launcher.py --check        # status Install/Play (JSON)
python3 cxw-x-thyo-launcher/launcher.py --whoami       # status login Ely.by (JSON)
python3 cxw-x-thyo-launcher/launcher.py --login-ely    # login Ely.by (headless)
python3 cxw-x-thyo-launcher/launcher.py --check-update # info rilis terbaru (JSON)
```

Detail lengkap ada di [cxw-x-thyo-launcher/README.md](cxw-x-thyo-launcher/README.md),
termasuk cara build paket Linux `.deb`/portable dan macOS `.app`.

## CI

[.github/workflows/cxw-x-thyo-launcher.yml](.github/workflows/cxw-x-thyo-launcher.yml)
membangun game per OS/arsitektur (Linux amd64+arm64, macOS Intel + Apple Silicon),
memaketkannya ke dalam `.deb`/`.tar.gz`/`.app`, dan melampirkannya ke rilis pada tag `v*`.

---

ThyoMC Launcher oleh CoCo X Who? — game-nya adalah CxW X Thyo (Minecraft: Rust Edition):
binary hasil build upstream tetap bernama file internal `cxw-rust-system` dan dijalankan
launcher lewat link `cxw-x-thyo`. Lisensi: lihat [LICENSE](LICENSE).
Proyek ini tidak terafiliasi dengan Mojang/Microsoft.
