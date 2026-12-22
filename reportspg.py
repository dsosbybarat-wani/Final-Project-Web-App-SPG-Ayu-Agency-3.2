"""Pintu masuk aplikasi. Kode tiap menu ada di folder modul/ (lihat PETA_FILE.md).

Semua bagian dimuat berurutan ke satu namespace, sama seperti saat masih satu file.
Urutan daftar di bawah jangan diubah.
"""
import os as _muat_os

_muat_daftar = [
    "inti/konfigurasi.py",
    "inti/data_dasar.py",
    "operasional/baca_file_penjualan.py",
    "inti/format_waktu.py",
    "operasional/unggah_laporan.py",
    "inti/master_lokasi.py",
    "inti/akses_pin.py",
    "inti/backup.py",
    "data_lanjutan/jalankan_sql.py",
    "inti/sinkron_supabase.py",
    "inti/jadwal_dasar.py",
    "inti/target.py",
    "inti/geo.py",
    "inti/tampilan.py",
    "master_data/hak_akses.py",
    "master_data/geotag.py",
    "monitoring/analitik.py",
    "master_data/brand_target.py",
    "monitoring/dashboard.py",
    "master_data/lokasi_warkop.py",
    "inti/login_admin.py",
    "monitoring/peta_rute.py",
    "monitoring/laporan_masuk.py",
    "operasional/jadwal.py",
    "evaluasi/leaderboard_spg.py",
    "operasional/hari_ini.py",
    "inti/menu_admin.py",
    "master_data/spg_supervisi.py",
    "data_lanjutan/sql_editor.py",
    "master_data/team_brand.py",
    "master_data/nama_team.py",
    "master_data/kendaraan.py",
    "master_data/harga_rokok.py",
    "master_data/fee.py",
    "inti/stok_harga_fee.py",
    "inti/status_warkop.py",
    "inti/titik_terkunci.py",
    "inti/transaksi.py",
    "data_lanjutan/backup_unduh.py",
    "inti/data_admin.py",
    "inti/master_team_spg.py",
    "lapangan/rekap_penjualan.py",
    "lapangan/halaman_spg_supervisi.py",
    "operasional/unggah_data.py",
    "evaluasi/budget.py",
    "lapangan/validasi_titik_lkk.py",
    "lapangan/peta_titik.py",
    "master_data/validasi_lkk.py",
    "inti/routing_admin.py",
]

for _muat_nama in _muat_daftar:
    _muat_path = _muat_os.path.join(_muat_os.path.dirname(_muat_os.path.abspath(__file__)), "modul", _muat_nama)
    with open(_muat_path, encoding="utf-8") as _muat_file:
        exec(compile(_muat_file.read(), _muat_path, "exec"), globals())



# ====================================================
# ROUTING HALAMAN STREAMLIT SAAT FILE DIJALANKAN LANGSUNG
# ====================================================
if __name__ == "__main__":
    page = st.navigation(
        [
            st.Page(
                "pages/SPG_Reguler.py",
                title="SPG Reguler",
                icon="📝",
                default=True,
            ),
            st.Page(
                "pages/Penjualan_Event.py",
                title="Penjualan Event",
                icon="🎪",
            ),
        ],
        position="sidebar",
    )
    page.run()
