"""Login-first Streamlit entry point."""

from __future__ import annotations

import logging

import streamlit as st
from dotenv import load_dotenv

from nexora_career_navigator.api.client import APIClientError, CareerAPIClient
from nexora_career_navigator.auth.login_page import render as render_login
from nexora_career_navigator.core.branding import APP_NAME
from nexora_career_navigator.core.schemas import StudentState, revalidate_model
from nexora_career_navigator.core.ui_style import apply_nexora_styles
from nexora_career_navigator.ui import load_state, render_app

load_dotenv()
logging.basicConfig(level=logging.INFO)
st.set_page_config(
    page_title=f"{APP_NAME} | Built by Team Nexora",
    page_icon="NEXORA",
    layout="wide",
)
apply_nexora_styles()

st.session_state.setdefault("authenticated_user", None)
st.session_state.setdefault("career_state", None)

user = st.session_state.authenticated_user
if not user:
    render_login(CareerAPIClient())
    st.markdown(
        "<div style='text-align:center;color:#8f9ab3;padding:1.5rem 0'>Built by Team Nexora</div>",
        unsafe_allow_html=True,
    )
    st.stop()

if not isinstance(user, dict) or not user.get("access_token") or not user.get("username"):
    st.session_state.authenticated_user = None
    st.session_state.career_state = None
    st.warning("Your login session is invalid. Please sign in again.")
    render_login(CareerAPIClient())
    st.stop()

api_client = CareerAPIClient(token=user.get("access_token"))
try:
    if st.session_state.get("career_state") is None:
        st.session_state.career_state = load_state(api_client)
    state = revalidate_model(StudentState, st.session_state.career_state)
    st.session_state.career_state = state
    render_app(state, api_client, str(user["username"]))
except APIClientError as exc:
    if exc.status_code == 401:
        st.session_state.authenticated_user = None
        st.session_state.career_state = None
        st.warning("Your login session expired. Please sign in again.")
        render_login(CareerAPIClient())
        st.stop()
    logging.error("FastAPI backend request failed: %s", exc)
    st.error(f"Career backend unavailable: {exc}")
    st.info("Check that the backend is deployed and NEXORA_API_URL points to its public URL.")
