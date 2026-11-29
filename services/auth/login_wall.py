import streamlit as st

from services.persistence.exercise_repository import authenticate, set_pin


def render_login_wall():
    if st.session_state.get("user_id") is not None:
        return True

    st.markdown(
        """
        <div class="ff-header">
          <div class="ff-brand">FORM<span>FORGE</span></div>
          <div class="ff-tagline">Your camera counts the reps. Your coach keeps your form honest.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("#### What should we call you?")
    st.caption("First time here? Just type a name and you're in. Add a PIN if you don't want anyone else using it.")

    with st.form("login_form", clear_on_submit=False):
        username = st.text_input("Your name", placeholder="e.g. Rahul", max_chars=40)
        pin = st.text_input("PIN (optional)", type="password", max_chars=12,
                            help="Only needed if you set one before.")
        submitted = st.form_submit_button("Let's go", type="primary", use_container_width=True)

    if submitted:
        user, error = authenticate(username, pin)
        if error:
            st.error(error)
            return False
        st.session_state["user_id"] = user["id"]
        st.session_state["username"] = user["username"]
        st.session_state["has_pin"] = bool(user["pin_hash"])
        st.rerun()

    return False


def render_account_controls():
    """Sidebar widgets: optional PIN setup and logout."""
    if not st.session_state.get("has_pin"):
        with st.expander("🔒 Lock your name with a PIN"):
            pin = st.text_input("Pick a PIN", type="password", max_chars=12, key="new_pin")
            if st.button("Save PIN", key="save_pin") and pin:
                set_pin(st.session_state.user_id, pin)
                st.session_state.has_pin = True
                st.success("Done. You'll need this PIN next time.")

    if st.button("Log out", key="logout_button", disabled=st.session_state.get("workout_started", False)):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()
