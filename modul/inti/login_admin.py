
# ====================================================
# ADMIN: LOGIN DAN AUTENTIKASI
# ====================================================
# Source: pages/admin/login.py
def render_admin_login():
    st.markdown(
        """
        <div class="login-header">
            <div style="font-size: 2.2rem; margin-bottom: 4px;">🔐</div>
            <span class="login-kicker">AYU AGENCY · CONTROL CENTER</span>
            <h1>PORTAL ADMIN &amp; SUPERVISOR</h1>
            <p>Kelola data master dan pantau operasional lapangan dari satu tempat.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        with st.form("form_admin_portal_login"):
            admin_pass_main = st.text_input("Kata Sandi Admin", type="password", placeholder="Masukkan kata sandi admin")
            btn_admin_portal = st.form_submit_button("🔓 Masuk Halaman Admin", type="primary", width="stretch")
            if btn_admin_portal:
                if verify_admin_password(admin_pass_main):
                    st.session_state["admin_logged_in"] = True
                    st.session_state["admin_view"] = "Dashboard"
                    st.rerun()
                else:
                    st.error("❌ Kata sandi admin salah!")
    st.stop()
