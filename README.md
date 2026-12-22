# Ayu Agency - Laporan & Monitoring SPG

Panduan alur kerja, data, dan pengelolaan aplikasi operasional Ayu Agency.

## Gambaran Sistem

Sistem berjalan sebagai aplikasi Streamlit dengan dua alur yang datanya terpisah:

- **Operasional reguler**: SPG, Supervisi, rekapitulasi penjualan, dan panel Admin.
- **Penjualan Event**: pencatatan stok dan transaksi event, dikelola terpisah dari
  jadwal dan data transaksi reguler.

Pada aplikasi reguler, jadwal harian menentukan team, personel, kendaraan, wilayah,
dan lokasi kerja. Entry transaksi disimpan lebih dahulu ke penyimpanan lokal lalu
disinkronkan ke Supabase. Admin mengelola master, memantau laporan, dan mengatur
backup. Akses **Admin Event** dan **Team Event** hanya berlaku di halaman Event.

## Diagram Arsitektur

```mermaid
flowchart TB
    SPG["SPG"]
    SUP["Supervisi"]
    REKAP["Rekapitulasi"]
    ADM["Admin reguler"]
    EVENTTEAM["Team Event"]
    EVENTADM["Admin Event"]
    ST["Aplikasi Reguler\nreportspg.py + modul/"]
    EVENT["Halaman Event\nevent_mode.py"]
    GEO["GeoJSON Wilayah\nSurabaya Barat / Gresik"]
    LOCAL["Penyimpanan lokal\nCSV, Excel, JSON, journal"]
    SHEET["Google Spreadsheet"]
    GAS["Google Apps Script\nWeb App"]
    SUPABASE["Supabase\nbackup + app_entries"]
    EVENTFILE["data_event.json"]
    EVENTBACKUP["Supabase\napp_event_backups"]

    SPG --> ST
    SUP --> ST
    REKAP --> ST
    ADM --> ST
    EVENTTEAM --> EVENT
    EVENTADM --> EVENT
    ST --> GEO
    ST <--> LOCAL
    ST --> GAS
    GAS <--> SHEET
    ST <--> SUPABASE
    EVENT <--> EVENTFILE
    EVENT <--> EVENTBACKUP
```

## Komponen Utama

| Komponen | Lokasi | Tanggung Jawab |
|---|---|---|
| Entry dan pemuatan modul reguler | `reportspg.py` | Memuat berkas `modul/` secara berurutan dan mengatur navigasi aplikasi reguler |
| Halaman aplikasi reguler | `pages/SPG_Reguler.py` | Menjalankan login SPG/Supervisi, rekapitulasi, dan panel Admin |
| Proses lapangan | `modul/lapangan/` | Form transaksi SPG, entry Supervisi, validasi lokasi, serta peta LKK |
| Menu dan halaman Admin | `modul/inti/menu_admin.py`, `modul/inti/routing_admin.py`, `modul/master_data/`, `modul/monitoring/`, `modul/evaluasi/` | Navigasi, konfigurasi master, operasional, monitoring, dan evaluasi |
| Halaman Penjualan Event | `pages/Penjualan_Event.py`, `event_mode.py` | Alur Event terpisah, termasuk team/PIN, stok, penjualan, rekonsiliasi, dan laporan |
| Master jadwal dan helper | `schedule_entry.py`, `shared_helpers.py` | Membaca/menyimpan jadwal, penugasan, dan file secara atomik |
| Penyimpanan reguler | CSV, Excel, JSON, journal transaksi | Data kerja lokal; entry transaksi baru juga masuk antrean sinkronisasi Supabase |
| Penyimpanan Event | `data_event.json` | Data Event terpisah dari transaksi reguler |
| Batas geografis | `Surabaya Barat.geojson`, `Gresik.geojson` | Validasi dan tampilan lokasi dalam wilayah kerja |
| Backup dan sinkronisasi | Supabase REST API; Google Apps Script + Google Spreadsheet | Snapshot, sinkronisasi entry, dan pemulihan data |

`reportspg.py` adalah pemuat modul dan router, bukan satu-satunya tempat
implementasi. Halaman reguler memakai fungsi di `modul/`; Event berjalan melalui
`event_mode.py` dan menyimpan data terpisah.

## Menjalankan Aplikasi

Untuk menjalankan aplikasi reguler dan halaman Event secara lokal:

```bash
pip install -r requirements.txt
streamlit run reportspg.py
```

Atur `ADMIN_PASSWORD` sebelum memakai panel Admin. Untuk backup, restore, dan
sinkronisasi transaksi Supabase, atur `SUPABASE_URL` serta `SUPABASE_KEY` di
Streamlit secrets atau environment. Jangan commit file secret atau service-role
key. Integrasi Google Sheets hanya diperlukan jika fitur backup/load Google Sheets
digunakan.

## Alur Data

### Login dan Penentuan Jadwal

1. Pada aplikasi reguler, pilih **SPG**, **Supervisi**, atau **Rekapitulasi Penjualan**.
   Panel Admin dibuka terpisah melalui tombol **Masuk Panel Admin**.
2. SPG dan Supervisi memilih team dari jadwal hari berjalan. Sistem mengisi wilayah,
   kecamatan/sektor, nama personel, kendaraan, dan tugas dari jadwal yang aktif.
3. Login lapangan hanya dapat dilanjutkan jika team memiliki jadwal. Supervisi wajib
   memakai PIN dan jadwalnya harus memiliki tepat satu plat kendaraan yang konsisten.
   PIN SPG diwajibkan jika opsi tersebut diaktifkan Admin pada menu **PIN & Hak Akses**.
4. Rekapitulasi memilih team dan tanggal, lalu menampilkan rekap tanpa membuka form
   entry transaksi.
5. Panel Admin menggunakan kata sandi `ADMIN_PASSWORD` dan memiliki navigasi
   Monitoring, Evaluasi, Operasional, Master Data, serta Data & Lanjutan.

### Pelaporan SPG

1. Browser meminta koordinat GPS. Pemeriksaan geofence menggunakan GeoJSON dan
   mengikuti pengaturan Admin; kondisi GPS/poligon yang tidak dapat diverifikasi
   ditampilkan kepada pengguna.
2. Team, SPG, lokasi, dan daftar brand mengikuti jadwal serta master. Brand yang
   dapat dipilih mengikuti alokasi brand team.
3. Form mencatat konsumen, jumlah bungkus, gender, rentang umur, kontak, dan rokok
   asal (BUMO). **Simpan Draft** hanya menyimpan sementara pada sesi browser;
   **Kirim Laporan** menyimpan transaksi.
4. Transaksi baru masuk ke `rekap_laporan_spg.csv` melalui journal lokal, lalu
   disinkronkan ke Supabase `app_entries`. Jika koneksi gagal, entry tetap di lokal
   dan menunggu sinkronisasi ulang.
5. Harga, omzet, target, fee, dan skema management fee yang relevan disimpan sebagai
   snapshot transaksi agar evaluasi historis tidak bergantung pada perubahan master
   di masa mendatang.

### Pelaporan Supervisi

1. Supervisi masuk dengan team, PIN, dan satu plat kendaraan sesuai jadwal, lalu
   memilih kecamatan dan titik Warkop/LKK.
2. Jika titik belum ada, Supervisi dapat mengajukan LKK baru beserta nama, alamat,
   dan GPS. Sistem memeriksa poligon kecamatan serta memberi peringatan untuk
   kemungkinan titik duplikat; titik baru menunggu pemeriksaan Admin.
3. Supervisi dapat mengirim laporan ketidaksesuaian nama, alamat, atau koordinat
   master. Admin meninjau laporan dan dapat menyetujui usulan koreksi koordinat.
4. Setelah SPG selesai berjualan di titik tersebut, Supervisi memasukkan jumlah
   kontak konsumen total team (bukan per SPG atau per brand). Entry disimpan ke
   `rekap_kontak_supervisi.csv` dan disinkronkan ke Supabase `app_entries`.
5. Rekap menggabungkan data kontak Supervisi dengan transaksi SPG untuk menampilkan
   konsumen beli, jumlah SPG, bungkus, dan omzet per team/lokasi.

### Rekapitulasi Penjualan

Mode ini menampilkan laporan untuk team dan tanggal pilihan, termasuk stok yang
dibawa, penjualan per SPG, stok terjual/sisa, kunjungan Warkop wajib, dan titik yang
dikunjungi. Dari mode ini, stok tidak dapat dikoreksi; perubahan dilakukan melalui
alur Supervisi atau Admin yang sesuai.

### Penjualan Event

Halaman **Penjualan Event** berjalan terpisah dari aplikasi reguler dan tidak
menggunakan jadwal, geofence, atau alokasi brand reguler.

1. **Admin Event** masuk dengan `ADMIN_PASSWORD`, membuat atau membuka Event, lalu
   mengatur produk, team, kanal, anggota/PIN, dan stok.
2. **Team Event** memilih Event yang terbuka dan team-nya, lalu masuk dengan PIN
   team untuk mencatat kegiatan penjualan dan pergerakan stok.
3. Admin meninjau rekonsiliasi, menutup atau membuka kembali Event, dan mengunduh
   laporan Excel. Event yang ditutup mengunci penjualan dan pergerakan stok.
4. Data Event disimpan terpisah di `data_event.json`. Perubahan mencoba membuat
   backup ke tabel Supabase `app_event_backups`; Admin juga dapat memuat snapshot
   Event terbaru setelah memeriksa dan mengonfirmasi penggantian data lokal.

### Panel Admin dan Master Warkop

Panel Admin memiliki kelompok menu **Monitoring**, **Evaluasi**, **Operasional**,
**Master Data**, dan **Data & Lanjutan**. Isinya mencakup Dashboard, Hari Ini,
Leaderboard, peta, evaluasi, jadwal, upload data, log perubahan jadwal, master
personel/team/brand/harga/fee/kendaraan, backup, dan SQL Editor Supabase.

Di **Master Data → Lokasi Warkop → Kelola Warkop Aktif**, Admin dapat mencari nama
Warkop/LKK dengan mengetik sebagian nama. Tabel menampilkan kota, kecamatan/daerah,
alamat, status kunjungan, latitude, dan longitude dari master aktif. Latitude dan
longitude pada tabel ini hanya untuk dilihat; perubahan koordinat dilakukan melalui
alur validasi atau pengelolaan master yang disediakan.

### Upload Laporan Supervisi

Admin dapat mengimpor CSV atau Excel dari menu **Operasional → Upload Data**,
lalu pilih tab **Supervisi**. Upload penjualan tersedia di tab **Penjualan** pada
menu yang sama. Kolom wajib: `Waktu`, `Promotor`, `Kota_Kab`, `Kecamatan`,
`Warkop_LKK`, dan `Jumlah_Kontak_Manual`. Excel memakai sheet
`Rekap_Kontak_Supervisi` jika tersedia, atau sheet pertama. Mode gabung
menghapus duplikasi berdasarkan waktu, team, wilayah, titik LKK, dan jumlah
kontak; data disimpan ke `rekap_kontak_supervisi.csv`.

### Template Jadwal SPG

1. Pada tab **Download / Upload Excel**, pilih tanggal acuan untuk minggu template
   lalu unduh file Excel.
2. Template berisi daftar kecamatan Surabaya dan Gresik, kolom Nama Team serta
   Kendaraan/Plat Nomor untuk Senin–Jumat, dan pilihan team/plat dari master data.
3. Pada entry jadwal manual, pilihan SPG dan Supervisi hanya berasal dari Master
   Data. Upload format personel juga menolak nama SPG/Supervisi yang tidak terdaftar.
4. Isi jadwal pada file tersebut lalu unggah melalui menu yang sama. Format header
   template sudah sesuai dengan validator upload jadwal. Kolom tanggal memakai
   `YYYY-MM-DD` (contoh `2026-11-30`), tanpa jam; format yang sama digunakan pada
   unduhan jadwal dan backup/restore Google Sheets.

### Log Perubahan Jadwal

Perubahan yang disimpan melalui entry jadwal, editor **Hari Ini**, penghapusan,
dan penggantian jadwal melalui Excel dicatat pada `jadwal_perubahan_log.json`.
Log menyimpan kondisi sebelum/sesudah, tanggal kerja, lokasi, team, SPG,
Supervisi, kendaraan/brand bila tersedia, waktu perubahan, serta peran pelaku.
Riwayat dimulai saat fitur log diterapkan; jadwal lama tidak diubah atau
direkonstruksi. Login admin saat ini memakai kata sandi bersama, sehingga log
hanya dapat menyebut peran **Admin**, bukan identitas orang tertentu.
Log disertakan dalam snapshot backup Supabase. Perubahan langsung di luar form
jadwal aplikasi dan kegagalan penyimpanan parsial tidak dapat dipastikan tercatat.

### Sinkronisasi Google Sheets

1. Tombol backup mengirim snapshot lengkap melalui HTTP POST ke Google Apps Script:
   empat dataset utama dan 18 data master (22 tab), termasuk Master Fee SPG &
   Supervisi serta Master Management Fee. Data Penjualan Event memakai penyimpanan
   dan backup Supabase tersendiri, bukan tab Google Sheets ini.
2. Tombol load menerima snapshot dari Sheet, menampilkan pratinjau, lalu menulisnya
   kembali ke CSV/Excel dan file master lokal. Bagian yang tidak ada pada snapshot
   lama dipertahankan.
3. Atur `GOOGLE_SHEET_TOKEN` pada Streamlit secrets atau environment. Apps Script
   harus mengembalikan daftar `updated_sheets` setelah backup dan `loaded_sheets`
   beserta `datasets`/`master_data` setelah load. Jika konfirmasi tab tidak tersedia,
   deploy ulang Apps Script sebelum menggunakan backup/restore.
4. Source Apps Script ada di [GoogleAppsScript.gs](./GoogleAppsScript.gs). Salin ke
   project Apps Script yang terhubung ke Spreadsheet, lalu atur Script Properties
   `GOOGLE_SHEET_TOKEN` dengan nilai yang sama seperti di Streamlit. Untuk project
   standalone, tambahkan `SPREADSHEET_ID`. Setelah itu deploy Web App sebagai versi
   baru (execute as pemilik script; akses `Anyone`, token tetap divalidasi), lalu perbarui
   `WEB_APP_URL` aplikasi dengan URL deployment tersebut.

### Evaluasi Budget dan Master Fee

Menu **Admin → Master Data → Fee SPG & Supervisi** menyimpan nominal harian pada
`master_fee_spg_supervisi.json`. Master menyediakan pilihan tarif Lama (SPG
Rp350.000/orang/hari dan Supervisi Rp200.000/unit/hari) atau tarif Baru
(contoh awal: SPG Rp450.000/orang/hari dan Supervisi Rp250.000/unit/hari);
keduanya dapat disunting dan tarif Lama aktif secara default. Tarif yang dipilih
digunakan dalam perhitungan Budget/tagihan. Tagihan menghitung satu unit Supervisi
untuk setiap dua SPG, sesuai rumus tagihan. Menu **Admin → Evaluasi → Evaluasi Budget**
menghitung biaya harian dari jumlah SPG unik yang memiliki transaksi pada
setiap team/hari, ditambah Fee Supervisi dan Management Fee sesuai skema master
yang dipilih. Cost Ratio adalah total biaya tersebut dibagi omzet Rupiah
(jumlah bungkus × harga konsumen di Master Harga); bila omzet nol, rasio
ditampilkan sebagai “—”. Filter Tahun, Bulan, dan Nama Team berlaku untuk kedua
tab.

Menu **Admin → Master Data → Management Fee** menyediakan dua pilihan yang
saling eksklusif: 15% jika target tercapai dan 10% jika tidak tercapai, atau
Default Management Fee 10% untuk semua kondisi. Pilihan disimpan di
`master_management_fee.json`, dimasukkan ke backup/restore Google Sheets dan
Supabase, dan digunakan kembali setelah refresh atau reboot.

### Backup Supabase

1. Tombol **Backup ke Supabase** menyimpan snapshot ke tabel
   `public.app_backups` melalui Supabase REST API. Snapshot mencakup rekap laporan
   dan Supervisi, jadwal dan detail/auditnya, master Warkop/LKK, status kunjungan,
   Master BUMO, stok, titik LKK terkunci, pengaturan geotag, foto SPG, hak akses,
   GeoJSON, seluruh master/konfigurasi, serta data Event pada
   `master_data.data_event`. Snapshot baru memiliki
   SHA-256 fingerprint; snapshot versi 1 yang lebih lama tanpa fingerprint tetap
   dapat dibaca.
2. Jalankan migrasi
   [`supabase/migrations/202612220002_rolling_automatic_backups.sql`](supabase/migrations/202612220002_rolling_automatic_backups.sql)
   di SQL Editor Supabase. Migrasi menyiapkan tabel backup jika belum ada dan
   menambahkan `backup_key` unik untuk snapshot otomatis berjalan. Baris lama tidak
   dihapus.

3. Atur `SUPABASE_URL` dan `SUPABASE_KEY` pada Streamlit secrets, environment,
   atau file lokal `config/.env`. `SUPABASE_KEY` harus berupa service-role key
   karena tabel tidak membuka akses insert publik; simpan hanya di server dan
   jangan masukkan ke source code atau commit.

   Contoh `.streamlit/secrets.toml`:

   ```toml
   SUPABASE_URL = "https://<project-ref>.supabase.co"
   SUPABASE_KEY = "<service-role-key>"
   ```

4. Backup otomatis memakai satu baris berjalan (`backup_key=automatic_current`)
   yang diperbarui saat isi data berubah; isi snapshot yang sama tidak dikirim
   ulang. Tombol **Backup ke Supabase** tetap membuat checkpoint riwayat baru.
   Snapshot lama yang sudah tersimpan tidak dihapus oleh sistem ini. Sebelum restore, aplikasi
   menyimpan safety snapshot lokal di `.supabase_restore_safety/latest.json`.
   Pratinjau dan konfirmasi wajib dilakukan sebelum perubahan. Pilih **Full replace**
   untuk seluruh data, **Master replace** untuk master/konfigurasi/jadwal,
   **Data replace** untuk laporan/rekap/transaksi, atau **Merge** untuk menambahkan
   data tanpa menghapus lokal (data dengan identitas sama diambil dari snapshot).
   Restore memakai jurnal durable untuk rollback setelah kegagalan/crash.
5. Saat proses aplikasi mulai, sistem mencoba memulihkan snapshot Supabase terbaru
   satu kali per proses server. Setelah snapshot diterapkan, entry transaksi
   `app_entries` yang lebih baru diputar ulang; transaksi lokal yang belum terkirim
   tetap berada di journal/antrean sampai sinkronisasi berhasil.
6. Perubahan file oleh Admin dapat memicu backup otomatis. Tetap gunakan **Backup ke
   Supabase** sebelum pekerjaan pemulihan atau perubahan besar, lalu periksa waktu
   backup terakhir.

### Undo / hapus tindakan Supervisi LKK

Admin dapat membuka **Master Data → Lokasi Warkop → Validasi Koordinat →
Undo / Hapus Tindakan Supervisi** untuk menghapus laporan Supervisi beserta
review Admin dan riwayat koreksi koordinatnya, atau menghapus satu titik lock.
Penghapusan permanen meminta konfirmasi. Jika koreksi koordinat yang dipilih
bukan koreksi terakhir untuk LKK tersebut, hapus koreksi terbaru terlebih dahulu
agar urutan koordinat tidak rusak. Saat menghapus koreksi terakhir, koordinat
master dikembalikan ke nilai sebelumnya jika nilai master masih sama dengan hasil
koreksi; perubahan manual yang berbeda tidak ditimpa. Menghapus pengajuan LKK baru
yang sudah disetujui juga menghapus titik itu dari master, status kunjungan, dan
lock terkait; data transaksi lama tidak ikut dihapus.

Sebelum tombol digunakan, terapkan migrasi
[`supabase/migrations/202612220001_lkk_admin_delete_supervisor_action.sql`](supabase/migrations/202612220001_lkk_admin_delete_supervisor_action.sql)
di Supabase SQL Editor. RPC penghapusan hanya dapat dipanggil dengan role
`service_role`; aplikasi memakai `SUPABASE_KEY` yang disimpan di server.
Permintaan REST untuk membaca data validasi LKK memakai secret
`SUPABASE_VALIDATION_KEY`; pastikan key tersebut memiliki akses sesuai policy/RLS
tabel validasi yang digunakan aplikasi.

### Sinkronisasi Entry SPG dan Supervisi

Entry baru penjualan SPG dan laporan Supervisi dikirim satu per satu ke
`public.app_entries`; entry lama tidak ditulis ulang. Buat tabel ini di Supabase
SQL Editor satu kali:

```sql
create table if not exists public.app_entries (
    id uuid primary key,
    entry_type text not null check (entry_type in ('spg_sale', 'supervisor_report')),
    created_at timestamptz not null default now(),
    data jsonb not null
);

alter table public.app_entries enable row level security;
```

Setelah tabel dibuat, terapkan migrasi
[`supabase/migrations/202612170001_app_entries_mutations.sql`](supabase/migrations/202612170001_app_entries_mutations.sql)
di SQL Editor untuk menambahkan operasi `insert`/`update`/`delete`, identitas
record, data sebelum perubahan, dan indeks replay. Perubahan yang dikirim ulang
memakai ID entry tetap agar retry tidak menggandakan operasi; startup menerapkan
journal secara berurutan dan idempoten.

Sinkronisasi menggunakan `SUPABASE_URL` dan `SUPABASE_KEY` yang sama dengan
snapshot backup. Kunci service-role tetap hanya disimpan di Streamlit secrets atau
environment. Jika Supabase tidak tersedia, entry tetap tersimpan lokal dan menunggu
pengiriman ulang; ID unik mencegah duplikasi saat pengiriman dicoba kembali.

### Backup Penjualan Event

Data Event tersimpan di `data_event.json` dan juga tercakup dalam snapshot reguler
`public.app_backups`. Selain itu, backup Event memakai tabel terpisah
`public.app_event_backups`. Tabel dan indeks rolling backup disiapkan oleh migrasi
`202612220002_rolling_automatic_backups.sql`.

Backup otomatis Event memperbarui satu baris berjalan saat data Event berubah.
Admin Event juga dapat memilih
**Backup & load backup Supabase Event** untuk membuat backup atau memulihkan snapshot
terbaru; pemulihan meminta konfirmasi karena mengganti seluruh data Event lokal.
Tombol backup manual tetap membuat checkpoint terpisah. Semua backup memakai
`SUPABASE_URL` dan `SUPABASE_KEY`.

## Penyimpanan dan Entitas

| Entitas | Sumber Penyimpanan |
|---|---|
| Rekap laporan konsumen | `rekap_laporan_spg.csv` |
| Rekap kontak supervisi | `rekap_kontak_supervisi.csv` |
| Jadwal SPG | `Jadwal SPG AA.xlsx` |
| Detail penugasan jadwal | `jadwal_spg_detail.json` |
| Nama team | `master_nama_team.json` |
| Nama Supervisi | `master_nama_supervisi.json` |
| Alokasi team dan merek | `master_team_brand.json` |
| Master merek | `master_brand_rokok.json` |
| Master target merek | `master_target_brand.json` |
| Master kendaraan | `master_plat_kendaraan.json` |
| Master Warkop/LKK | `WarkopLKK_Sudah_Validasi_Geotag.xlsx` |
| Journal transaksi dan antrean sinkronisasi | `ayu_transaction_journal.sqlite3` dan `supabase_entry_sync_queue.json` |
| Data Event | `data_event.json`; backup terpisah di `public.app_event_backups` |
| Snapshot operasional dan entry transaksi | Supabase `public.app_backups` dan `public.app_entries` |

Laporan konsumen memiliki data waktu, promotor/team, plat kendaraan, nama SPG,
wilayah, kecamatan, warkop/LKK, konsumen, demografi, merek, jumlah bungkus,
produktivitas, serta koordinat GPS.

## Lapisan Arsitektur

```text
Browser
  |
  v
Streamlit UI & Session State
  |
  v
Layanan Aplikasi/Pandas
  - validasi jadwal
  - geofencing
  - agregasi rekap
  - analitik dan peta
  |
  v
Layanan Transaksi
  - journal dan antrean lokal
  - sinkronisasi entry ke Supabase
  |
  +--> File-based Data Store
  - CSV
  - XLSX
  - JSON
  |
  +--> Supabase PostgreSQL
  |     - app_entries (sinkronisasi transaksi)
  |     - app_backups (snapshot operasional)
  |     - app_event_backups (snapshot Event terpisah)
  |
  +--> Google Apps Script / Google Sheets (backup/load opsional)
```

## Keamanan dan Operasional

Implementasi saat ini menyimpan status login pada Streamlit session state dan
mengambil password admin dari `ADMIN_PASSWORD` di secrets atau environment. Untuk
deployment produksi, rekomendasi minimum:

- Pindahkan autentikasi ke penyedia identity atau database akun dengan pembatasan
  per role.
- Jangan menyimpan password atau secrets langsung pada source code.
- Gunakan Google Secret Manager, environment variables, atau secret manager platform
  Streamlit.
- Tambahkan database relasional yang mendukung concurrent write dan audit trail.
- Batasi akses Sheet dan Web App Google Apps Script.
- Enkripsi backup dan koneksi; jangan menyimpan data pribadi berlebihan tanpa
  kebijakan retention.
- Tambahkan validasi server-side untuk GPS, jadwal, dan role meskipun lokasi sudah
  dipilih melalui UI.

## Arsitektur Target

Untuk skala lapangan yang lebih besar, batas yang disarankan adalah:

```mermaid
flowchart LR
    UI["Streamlit / Web Mobile"]
    API["REST API / FastAPI"]
    AUTH["Identity & RBAC"]
    APP["Business Services"]
    DB["PostgreSQL"]
    STORE["Object Storage"]
    GEO["Spatial Queries / PostGIS"]
    BI["Analytics / Export"]

    UI --> AUTH
    UI --> API
    API --> APP
    APP --> DB
    APP --> GEO
    APP --> STORE
    DB --> BI
```

Arsitektur target memisahkan presentation, authorization, business logic, dan data
store. PostgreSQL/PostGIS dapat menggantikan file lokal sebagai sumber kebenaran
utama, sementara Google Sheets dipertahankan sebagai saluran integrasi atau
backup, bukan database operasional utama.