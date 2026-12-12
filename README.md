# learning_security

Dua skrip untuk belajar paket TCP SYN dan memantau status HTTP(S). Monitor mendukung jumlah request tertentu atau pemantauan terus-menerus sampai Anda menghentikannya.

## Instalasi

Gunakan Python 3.10 atau lebih baru. Jalankan perintah dari direktori yang berisi `main.py`, `monitor.py`, dan `requirements.txt`.

### Linux/macOS

```sh
cd /home/rizal/MyProject/learning_security
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Ganti lokasi proyek pada perintah `cd` jika Anda menyimpan proyek di direktori lain. Jika `.venv` sudah ada, lewati langkah pembuatannya. Aktifkan kembali virtual environment setiap membuka terminal baru.

### Termux

```sh
pkg install python
cd ~/learning_security
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Sesuaikan direktori proyek. Pratinjau dan monitor HTTP berjalan tanpa root; pengiriman raw packet memerlukan perangkat dengan akses root.

### Windows PowerShell

Masuk ke direktori proyek, lalu jalankan:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Windows Command Prompt

```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

### Menjalankan tanpa aktivasi virtual environment

Linux/macOS/Termux:

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py -d 127.0.0.1 -p 8000
.venv/bin/python monitor.py --help
```

Windows PowerShell, termasuk jika aktivasi skrip diblokir:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py -d 127.0.0.1 -p 8000
.\.venv\Scripts\python.exe monitor.py --help
```

Contoh berikut memakai `python` setelah aktivasi. Anda juga dapat menggantinya dengan path interpreter di atas. Untuk keluar dari virtual environment, jalankan `deactivate`.

Gunakan `requirements.txt` untuk menginstal dependensi. Simpan folder cadangan `scapy_backup/` dengan nama tersebut; nama `scapy/` dapat menutupi paket dari virtual environment.

## Pratinjau paket TCP SYN

Contoh dengan opsi pendek:

```sh
python main.py -d 127.0.0.1 -p 8000
```

Contoh yang sama dengan opsi panjang:

```sh
python main.py --target 127.0.0.1 --port 8000
```

Alias lama `--ddos` juga menjalankan pratinjau jika Anda tidak menambahkan `--send`:

```sh
python main.py --ddos 127.0.0.1 --port 8000
```

Anda akan melihat `Preview: TCP SYN to 127.0.0.1:8000` dan header IP/TCP dengan flag `S`. Pratinjau tidak memerlukan server tujuan atau root. Opsi `--count` mengatur jumlah pengiriman saat memakai `--send`; pratinjau tetap menampilkan satu paket.

SYN adalah langkah pertama koneksi TCP: klien mengirim SYN, server membalas SYN-ACK, lalu klien mengirim ACK. Skrip ini mendemonstrasikan paket SYN dan tidak menyelesaikan handshake atau mengukur ketersediaan port.

## Mengirim paket ke loopback

Pengiriman menerima alamat loopback (`127.0.0.0/8`), dengan batas 1–100 paket dan jeda satu detik. Pada Linux, gunakan interpreter dari virtual environment saat menjalankan `sudo`.

Kirim satu paket dengan jumlah default:

```sh
sudo .venv/bin/python main.py -d 127.0.0.1 -p 8000 --send
```

Kirim tiga paket:

```sh
sudo .venv/bin/python main.py -d 127.0.0.1 -p 8000 --send --count 3
```

Gunakan alias pendek `-n` untuk jumlah paket:

```sh
sudo .venv/bin/python main.py --target 127.0.0.1 --port 8000 --send -n 3
```

Pada Windows, buka PowerShell sebagai Administrator, masuk ke direktori proyek, lalu jalankan:

```powershell
.\.venv\Scripts\python.exe main.py -d 127.0.0.1 -p 8000 --send --count 3
```

Pengiriman raw packet memerlukan izin root/administrator dan dukungan jaringan sistem operasi. Untuk Windows, ikuti [panduan instalasi Scapy](https://scapy.readthedocs.io/en/latest/installation.html#windows). Hasil `Sent 3/3 packet(s)` berarti skrip telah mengirim tiga paket; hasil itu tidak memastikan aplikasi tujuan menerima paket. Jika sistem menolak izin, gunakan pratinjau atau jalankan pengiriman dengan hak yang sesuai.

| Opsi `main.py` | Kegunaan | Nilai |
| --- | --- | --- |
| `-d`, `--target`, `--ddos` | Alamat tujuan | Wajib, satu alamat IPv4 |
| `-p`, `--port` | Port tujuan | Wajib, 1–65535 |
| `-n`, `--count` | Jumlah paket saat mengirim | 1–100, default 1 |
| `--send` | Aktifkan pengiriman | Tujuan loopback, jeda 1 detik |
| `-h`, `--help` | Tampilkan bantuan | Tanpa pengujian |

## Monitor HTTP(S)

Gunakan `--url` untuk memilih layanan yang ingin dipantau.

### Contoh lengkap dengan dua terminal

Di terminal pertama, masuk ke direktori proyek dan jalankan server lokal. Contoh ini membagikan isi folder `tests/` melalui loopback:

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory tests
```

Di terminal kedua, masuk ke direktori proyek, aktifkan virtual environment, lalu jalankan tiga request:

```sh
python monitor.py --url http://127.0.0.1:8000/ --count 3 --timeout 5
```

Jika server berjalan, laporan akan mencatat total `3`, berhasil `3`, gagal `0`, dan distribusi `200: 3`. Tekan `Ctrl+C` di terminal server setelah selesai.

### Variasi perintah monitor

Satu request dengan timeout default lima detik:

```sh
python monitor.py --url http://127.0.0.1:8000/
```

Tiga request dengan opsi pendek dan timeout dua detik:

```sh
python monitor.py --url http://127.0.0.1:8000/ -n 3 --timeout 2
```

Jumlah request dapat melebihi 100. Contoh 500 request:

```sh
python monitor.py --url http://127.0.0.1:8000/ --count 500 --timeout 5
```

Pemantauan lokal tanpa batas jumlah request:

```sh
python monitor.py --url http://127.0.0.1:8000/ --count 0 --timeout 5
```

Mode `--count 0` menampilkan `unlimited` pada progres. Monitor tetap memberi jeda satu detik setelah tiap request, menyimpan statistik ringkas, dan mencetak laporan parsial saat Anda menekan `Ctrl+C`.

URL dengan query string, memakai tanda kutip agar shell mempertahankan karakter `&`:

```sh
python monitor.py --url "http://127.0.0.1:8000/?probe=1&source=monitor" --count 2
```

Untuk layanan HTTPS milik Anda, ganti URL contoh berikut dengan endpoint yang berjalan dan memiliki sertifikat tepercaya:

```sh
python monitor.py --url https://layanan-anda.example/health --count 3 --timeout 5
```

`layanan-anda.example` adalah placeholder. Monitor memverifikasi sertifikat TLS; sertifikat yang tidak tepercaya akan menghasilkan kegagalan.

Tanpa aktivasi virtual environment, gunakan interpreter proyek:

```sh
.venv/bin/python monitor.py --url http://127.0.0.1:8000/ --count 3 --timeout 5
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe monitor.py --url http://127.0.0.1:8000/ --count 3 --timeout 5
```

### Mencoba laporan kegagalan

Dengan server lokal masih berjalan, minta path yang tidak ada untuk memperoleh HTTP `404`:

```sh
python monitor.py --url http://127.0.0.1:8000/tidak-ada --count 1
```

Laporan mencatat satu kegagalan dan status `404`. Untuk mencoba kegagalan koneksi, hentikan server dengan `Ctrl+C`, lalu jalankan:

```sh
python monitor.py --url http://127.0.0.1:8000/ --count 1 --timeout 1
```

Monitor menampilkan error koneksi, satu kegagalan, dan distribusi `FAILED: 1`. Jika ada layanan lain pada port tersebut, hasilnya mengikuti respons layanan itu.

| Opsi `monitor.py` | Kegunaan | Nilai |
| --- | --- | --- |
| `--url` | URL layanan yang ingin dipantau | Opsional, `http://` atau `https://`, tanpa kredensial |
| `-n`, `--count` | Jumlah request | Bilangan bulat positif tanpa batas maksimum; `0` berjalan sampai Ctrl+C; default 1 |
| `--timeout` | Timeout koneksi/pembacaan | Lebih dari 0 sampai 60 detik, default 5 |
| `-h`, `--help` | Tampilkan bantuan | Tanpa request |

Gunakan layanan milik sendiri atau yang mengizinkan pemantauan. Monitor menjalankan request berurutan dengan jeda satu detik dan mencatat redirect sebagai status `3xx` tanpa mengikuti URL tujuan.

Laporan menampilkan jumlah request selesai, keberhasilan (HTTP 2xx), kegagalan (status lain atau error koneksi), distribusi status, serta latensi minimum/rata-rata/maksimum. Latensi diukur sampai header respons diterima; body tidak diunduh. Statistik latensi hanya mencakup respons HTTP yang diterima, termasuk respons error. RPS mencakup waktu jeda dan kegagalan. Timeout berlaku untuk koneksi dan pembacaan, bukan batas total durasi proses; resolusi DNS atau server yang mengirim sangat lambat dapat membutuhkan waktu lebih lama.

`Ctrl+C` menghentikan monitor dan mencetak laporan parsial. Kedua skrip aman diimpor tanpa memulai pengujian.

## Bantuan dan pengujian

Lihat opsi kedua skrip:

```sh
python main.py --help
python monitor.py --help
```

Opsi `-h` setara dengan `--help`. Jalankan seluruh tes proyek dan periksa dependensi:

```sh
python -m unittest discover -s tests -v
python -m pip check
```

Tanpa aktivasi di Linux/macOS/Termux:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip check
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

Tes menggunakan server HTTP lokal dan menangkap paket di memori; tidak mengirim SYN ke jaringan atau menghubungi URL pihak ketiga. Tes tidak memerlukan root.

Gunakan `discover -s tests` seperti di atas. Discovery dari root dapat ikut mengimpor `scapy_backup/` lama dan gagal akibat API atau dependensi opsional cadangan tersebut.

## Menghentikan proses dan membaca kode keluar

Tekan `Ctrl+C` untuk menghentikan pengiriman, monitor, atau server lokal. Monitor mencetak laporan parsial untuk request yang sudah selesai.

| Kode keluar | Arti |
| --- | --- |
| `0` | Pengujian atau pratinjau berhasil |
| `1` | Kegagalan HTTP/koneksi, dependensi, atau izin pengiriman |
| `2` | Argumen tidak valid |
| `130` | Pengujian berhenti sebelum selesai |

Contoh argumen tidak valid yang akan ditolak sebelum pengiriman/request:

```sh
python main.py -d 127.0.0.1 -p 0
python main.py -d 127.0.0.1 -p 8000 --count 0
python monitor.py --url http://127.0.0.1:8000/ --timeout 0
```

## Mengatasi masalah saat menjalankan

| Masalah | Langkah |
| --- | --- |
| `No module named scapy` atau `requests` | Aktifkan `.venv`, lalu jalankan `python -m pip install -r requirements.txt` |
| Aktivasi PowerShell diblokir | Gunakan `.\.venv\Scripts\python.exe` tanpa aktivasi |
| `Permission error` saat `--send` | Gunakan hak raw socket yang sesuai atau jalankan pratinjau |
| Koneksi monitor ditolak | Jalankan server lokal dan cocokkan URL serta port |
| Port server `8000` sudah dipakai | Jalankan server pada `8001` dan ubah URL monitor menjadi `http://127.0.0.1:8001/` |
| URL tidak valid | Sertakan `http://` atau `https://`, gunakan tanda kutip untuk query string, dan hindari kredensial di URL |
