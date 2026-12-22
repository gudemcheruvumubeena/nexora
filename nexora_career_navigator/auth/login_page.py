"""Login-first Streamlit page with only account credentials."""

from __future__ import annotations

import streamlit as st

from nexora_career_navigator.api.client import APIClientError, CareerAPIClient
from nexora_career_navigator.core.branding import APP_NAME, LOGO_SVG


def render(api_client: CareerAPIClient) -> None:
    """Show login or signup; no application content is rendered here."""
    with st.container(key="login_panel"):
        st.markdown(
            f"<div style='display:flex;justify-content:center;margin:.3rem 0 1.25rem'>{LOGO_SVG}</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<h1 style='text-align:center;font-size:1.75rem;margin:.1rem 0 .65rem;white-space:nowrap'>{APP_NAME}</h1>",
            unsafe_allow_html=True,
        )
        if "signup_mode" not in st.session_state:
            st.session_state.signup_mode = False
        is_signup = st.session_state.signup_mode
        with st.form("account_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Create account" if is_signup else "Login", type="primary")
        if submitted:
            try:
                user = (
                    api_client.signup(username, password)
                    if is_signup
                    else api_client.login(username, password)
                )
                st.session_state.authenticated_user = user
                st.session_state.pop("signup_mode", None)
                st.rerun()
            except APIClientError as exc:
                st.error(str(exc))
        if is_signup:
            if st.button("Back to Login"):
                st.session_state.signup_mode = False
                st.rerun()
        elif st.button("Sign up"):
            st.session_state.signup_mode = True
            st.rerun()
