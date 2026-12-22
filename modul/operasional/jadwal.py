
# ====================================================
# ADMIN: ENTRY DAN MONITORING JADWAL SPG
# ====================================================
# Source: pages/admin/schedule.py
def render_admin_schedule():
    st.markdown("## 📅 Entry & Monitoring Jadwal SPG (Kecamatan, Team & Tanggal)")
    watch_schedule_files_for_auto_backup()
    render_schedule_entry()
    watch_schedule_files_for_auto_backup()
    st.stop()


EXCLUDED_EVALUATION_TEAM_KEYWORDS = ("forte",)
