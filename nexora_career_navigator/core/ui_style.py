"""Nexora UI styling shared by the login and authenticated workspace."""

from __future__ import annotations

import streamlit as st

from nexora_career_navigator.core.branding import (
    ACCENT_RGB,
    ACCENT_BLUE,
    ACCENT_BLUE_LIGHT,
    BACKGROUND_RGB,
    LIGHT_SLATE,
    MIDNIGHT_BLUE,
    MUTED,
    MUTED_RGB,
    SURFACE,
    SURFACE_ALT,
    SURFACE_RGB,
    TEXT,
)


def apply_nexora_styles() -> None:
    """Apply a responsive, brand-consistent Streamlit visual system."""
    st.markdown(
        f"""
        <style>
        :root {{
            --nexora-midnight: {MIDNIGHT_BLUE};
            --nexora-background: {LIGHT_SLATE};
            --nexora-panel: {SURFACE};
            --nexora-panel-alt: {SURFACE_ALT};
            --nexora-accent: {ACCENT_BLUE};
            --nexora-accent-light: {ACCENT_BLUE_LIGHT};
            --nexora-text: {TEXT};
            --nexora-muted: {MUTED};
            --nexora-border: rgba({MUTED_RGB}, .18);
        }}
        html, body, [data-testid="stAppViewContainer"] {{
            font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }}
        [data-testid="stIconMaterial"], .material-symbols-rounded {{
            font-family: "Material Symbols Rounded" !important;
            font-weight: normal;
            font-style: normal;
            font-size: 24px;
            line-height: 1;
            letter-spacing: normal;
            text-transform: none;
            white-space: nowrap;
            word-wrap: normal;
            direction: ltr;
            font-feature-settings: "liga";
            -webkit-font-feature-settings: "liga";
            -webkit-font-smoothing: antialiased;
        }}
        [data-testid="stAppViewContainer"] {{
            background:
                radial-gradient(ellipse at 5% 0%, rgba({ACCENT_RGB}, .07), transparent 34rem),
                radial-gradient(ellipse at 95% 82%, rgba(76, 115, 184, .05), transparent 38rem),
                var(--nexora-background);
        }}
        [data-testid="stMainBlockContainer"] {{
            max-width: 1180px;
            padding-top: 2rem;
            padding-bottom: 1.5rem;
        }}
        .st-key-login_panel {{
            width: min(100%, 470px);
            margin: .5rem auto 0;
            gap: .65rem;
        }}
        .st-key-login_panel [data-testid="stMarkdownContainer"] {{
            text-align: center;
        }}
        .st-key-login_panel [data-testid="stMarkdownContainer"] h1 {{
            line-height: 1.18;
        }}
        .st-key-login_panel [data-testid="stForm"] {{
            margin-top: .15rem;
        }}
        [data-testid="stHeader"] {{
            background: rgba({BACKGROUND_RGB}, .92);
        }}
        h1, h2, h3 {{
            letter-spacing: -.035em;
        }}
        [data-testid="stCaptionContainer"] p {{
            color: var(--nexora-muted);
        }}
        [data-testid="stForm"] {{
            border: 1px solid var(--nexora-border);
            border-radius: 20px;
            padding: 1.4rem 1.5rem 1rem;
            background: linear-gradient(145deg, rgba({SURFACE_RGB}, .98), rgba(232, 238, 246, .98));
            box-shadow: 0 20px 55px rgba(34, 54, 80, .12);
        }}
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stSelectbox"] [role="combobox"] {{
            border-radius: 11px;
        }}
        [data-testid="stTextInput"] label p {{
            font-weight: 600;
            color: var(--nexora-text);
        }}
        button[kind="primary"], [data-testid="stFormSubmitButton"] button {{
            border: 0 !important;
            border-radius: 11px !important;
            font-weight: 700 !important;
            transition: transform .16s ease, box-shadow .16s ease, filter .16s ease;
        }}
        button[kind="primary"]:hover, [data-testid="stFormSubmitButton"] button:hover {{
            transform: translateY(-1px);
            box-shadow: 0 10px 24px rgba({ACCENT_RGB}, .2);
            filter: brightness(1.05);
        }}
        [data-testid="stFormSubmitButton"] {{
            width: 100%;
        }}
        [data-testid="stFormSubmitButton"] button {{
            width: 100% !important;
            min-height: 2.8rem;
        }}
        [data-testid="stTabs"] [role="tablist"] {{
            gap: .35rem;
            border-bottom: 1px solid var(--nexora-border);
        }}
        [data-testid="stTabs"] button[role="tab"] {{
            border-radius: 10px 10px 0 0;
            padding: .8rem 1rem;
            color: var(--nexora-muted);
        }}
        [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            color: var(--nexora-accent);
        }}
        [data-testid="stMetric"] {{
            padding: 1rem 1.1rem;
            border: 1px solid var(--nexora-border);
            border-radius: 15px;
            background: rgba({SURFACE_RGB}, .92);
        }}
        [data-testid="stMetricLabel"] p {{
            color: var(--nexora-muted);
        }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
            border-color: var(--nexora-border);
            border-radius: 16px;
            background: linear-gradient(145deg, rgba({SURFACE_RGB}, .95), rgba(232, 238, 246, .86));
        }}
        [data-testid="stSidebar"] {{
            background: linear-gradient(180deg, #E9EFF7, {LIGHT_SLATE});
            border-right: 1px solid var(--nexora-border);
        }}
        .nexora-user-card {{
            display: flex;
            align-items: center;
            gap: .75rem;
            margin: 1rem 0 .45rem;
            padding: .8rem;
            border: 1px solid var(--nexora-border);
            border-radius: 14px;
            background: linear-gradient(135deg, rgba({ACCENT_RGB}, .1), rgba({SURFACE_RGB}, .94));
        }}
        .nexora-user-avatar {{
            display: grid;
            flex: 0 0 42px;
            width: 42px;
            height: 42px;
            place-items: center;
            border-radius: 13px;
            background: linear-gradient(135deg, var(--nexora-accent), var(--nexora-accent-light));
            color: var(--nexora-midnight);
            font-weight: 800;
        }}
        .nexora-user-label {{
            color: var(--nexora-muted);
            font-size: .64rem;
            font-weight: 750;
            letter-spacing: .12em;
        }}
        .nexora-user-name {{
            color: var(--nexora-text);
            font-size: 1rem;
            font-weight: 700;
            overflow-wrap: anywhere;
        }}
        [data-testid="stSidebar"] [data-testid="stButton"] button {{
            border-radius: 10px;
        }}
        [data-testid="stDownloadButton"] button {{
            border-radius: 10px;
        }}
        [data-testid="stProgressBar"] > div > div {{
            background: linear-gradient(90deg, var(--nexora-accent), var(--nexora-accent-light));
        }}
        @media (max-width: 700px) {{
            [data-testid="stMainBlockContainer"] {{
                padding: .65rem .85rem 1rem;
            }}
            .st-key-login_panel {{
                width: 100%;
                margin-top: .1rem;
                gap: .45rem;
            }}
            [data-testid="stForm"] {{
                padding: 1.1rem 1rem .8rem;
                border-radius: 16px;
            }}
            [data-testid="stTabs"] [role="tablist"] {{
                overflow-x: auto;
            }}
            [data-testid="stTabs"] button[role="tab"] {{
                white-space: nowrap;
                padding: .65rem .7rem;
                font-size: .85rem;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
