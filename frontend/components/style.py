import streamlit as st

PRIMARY = "#8B5CF6"
PRIMARY_DARK = "#7C3AED"
BACKGROUND = "#F5F3FF"
TEXT = "#1E1B4B"
SUBTEXT = "#6B7280"
BORDER = "#E5E7EB"

def inject_css() -> None:
    st.markdown(
        f"""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');

            :root {{
                --primary: {PRIMARY};
                --primary-dark: {PRIMARY_DARK};
                --bg: {BACKGROUND};
                --text: {TEXT};
                --subtext: {SUBTEXT};
                --border: {BORDER};
                --success: #10B981;
                --warning: #F59E0B;
                --danger: #EF4444;
                --info: #3B82F6;
            }}

            html, body, [data-testid="stAppViewContainer"] {{
                background: var(--bg);
                color: var(--text);
                font-family: 'Inter', ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            }}

            .block-container {{
                max-width: 1280px;
                padding: 28px 32px 56px;
            }}

            [data-testid="stSidebar"] {{
                background: #FFFFFF;
                border-right: 1px solid var(--border);
            }}

            [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
            [data-testid="stSidebar"] label {{
                color: var(--subtext);
            }}

            /* Replace Expand Sidebar >> button with Dashboard text */
            [data-testid="collapsedControl"] svg {{
                display: none !important;
            }}
            
            [data-testid="collapsedControl"] {{
                width: auto !important;
            }}

            [data-testid="collapsedControl"]::after {{
                content: "📊 Dashboard";
                display: flex;
                align-items: center;
                justify-content: center;
                background: #EDE9FE;
                color: #4F46E5;
                font-weight: 700;
                font-size: 0.9rem;
                padding: 8px 16px;
                border-radius: 8px;
                border: 1px solid #C4B5FD;
                box-shadow: 0 4px 12px rgba(139, 92, 246, 0.15);
                white-space: nowrap;
                transition: all 0.2s ease;
            }}

            [data-testid="collapsedControl"]:hover::after {{
                background: #DDD6FE;
                transform: translateY(-1px);
                box-shadow: 0 6px 16px rgba(139, 92, 246, 0.2);
            }}

            [data-testid="stSidebar"] h1 {{
                color: var(--text);
                font-size: 1.25rem;
                letter-spacing: 0;
            }}

            div[role="radiogroup"] label {{
                border-radius: 10px;
                padding: 8px 10px;
                margin-bottom: 4px;
                transition: background 160ms ease, color 160ms ease;
            }}

            div[role="radiogroup"] label:hover {{
                background: #EEF2FF;
            }}

            .hero {{
                background: linear-gradient(135deg, #FFFFFF 0%, #EDE9FE 55%, #DDD6FE 100%);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-radius: 16px;
                padding: 32px;
                margin-bottom: 28px;
                box-shadow: 0 10px 30px rgba(139, 92, 246, 0.1);
                animation: fadeIn 0.6s ease-out;
            }}

            .hero-kicker {{
                color: var(--primary);
                font-size: 0.78rem;
                font-weight: 800;
                letter-spacing: 0.08em;
                text-transform: uppercase;
                margin-bottom: 8px;
            }}

            .hero h1 {{
                color: var(--text);
                font-size: 2.35rem;
                line-height: 1.05;
                margin: 0 0 10px;
                letter-spacing: 0;
            }}

            .hero p {{
                color: var(--subtext);
                font-size: 1rem;
                line-height: 1.55;
                margin: 0;
                max-width: 760px;
            }}

            .card {{
                background: rgba(255, 255, 255, 0.7);
                backdrop-filter: blur(12px);
                -webkit-backdrop-filter: blur(12px);
                border: 1px solid rgba(255, 255, 255, 0.6);
                border-radius: 16px;
                box-shadow: 0 8px 32px rgba(31, 38, 135, 0.05);
                padding: 26px 28px;
                margin: 0 0 24px;
                animation: fadeIn 0.5s ease-out;
            }}

            @keyframes fadeIn {{
                from {{ opacity: 0; transform: translateY(15px); }}
                to {{ opacity: 1; transform: translateY(0); }}
            }}

            @keyframes slideInLeft {{
                from {{ opacity: 0; transform: translateX(-20px); }}
                to {{ opacity: 1; transform: translateX(0); }}
            }}

            @keyframes pulseGlow {{
                0%, 100% {{ box-shadow: 0 0 8px rgba(139, 92, 246, 0.2); }}
                50% {{ box-shadow: 0 0 20px rgba(139, 92, 246, 0.4); }}
            }}

            @keyframes countUp {{
                from {{ opacity: 0; transform: scale(0.5); }}
                to {{ opacity: 1; transform: scale(1); }}
            }}

            .card-title {{
                color: var(--text);
                font-size: 1.05rem;
                font-weight: 750;
                margin: 0 0 4px;
                letter-spacing: 0;
            }}

            .card-subtitle {{
                color: var(--subtext);
                font-size: 0.88rem;
                margin: 0 0 16px;
                line-height: 1.45;
            }}

            .mini-label {{
                color: var(--subtext);
                font-size: 0.78rem;
                font-weight: 700;
                letter-spacing: 0.02em;
                text-transform: uppercase;
                margin-bottom: 6px;
            }}

            /* ─── KPI Metric Cards ─────────────────── */

            .metric-card {{
                background: rgba(255, 255, 255, 0.85);
                backdrop-filter: blur(10px);
                border: 1px solid rgba(255, 255, 255, 0.8);
                border-radius: 16px;
                box-shadow: 0 8px 24px rgba(139, 92, 246, 0.08);
                padding: 22px;
                min-height: 118px;
                transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            }}

            .metric-card:hover {{
                transform: translateY(-4px) scale(1.02);
                box-shadow: 0 14px 32px rgba(139, 92, 246, 0.15);
                border-color: var(--primary);
            }}

            .metric-label {{
                color: var(--subtext);
                font-size: 0.78rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.04em;
                margin-bottom: 8px;
            }}

            .metric-value {{
                color: var(--text);
                font-size: 2rem;
                font-weight: 850;
                line-height: 1;
                animation: countUp 0.5s ease-out;
            }}

            .metric-note {{
                color: var(--subtext);
                font-size: 0.82rem;
                margin-top: 8px;
            }}

            /* ─── Colored KPI Variants ─────────────── */

            .kpi-card {{
                background: rgba(255, 255, 255, 0.9);
                backdrop-filter: blur(10px);
                border-radius: 16px;
                padding: 20px 22px;
                border-left: 4px solid var(--primary);
                box-shadow: 0 4px 16px rgba(0,0,0,0.04);
                transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
                animation: fadeIn 0.5s ease-out;
            }}
            .kpi-card:hover {{
                transform: translateY(-3px);
                box-shadow: 0 8px 24px rgba(139, 92, 246, 0.12);
            }}
            .kpi-card .kpi-icon {{
                font-size: 1.5rem;
                margin-bottom: 8px;
            }}
            .kpi-card .kpi-label {{
                color: var(--subtext);
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.05em;
            }}
            .kpi-card .kpi-value {{
                color: var(--text);
                font-size: 1.8rem;
                font-weight: 850;
                line-height: 1.1;
                margin: 4px 0;
                animation: countUp 0.6s ease-out;
            }}
            .kpi-card .kpi-note {{
                color: var(--subtext);
                font-size: 0.78rem;
            }}
            .kpi-card.purple {{ border-left-color: #8B5CF6; }}
            .kpi-card.blue {{ border-left-color: #3B82F6; }}
            .kpi-card.green {{ border-left-color: #10B981; }}
            .kpi-card.amber {{ border-left-color: #F59E0B; }}
            .kpi-card.rose {{ border-left-color: #F43F5E; }}
            .kpi-card.cyan {{ border-left-color: #06B6D4; }}

            /* ─── Pipeline Steps ───────────────────── */

            .pipeline-step {{
                display: flex;
                align-items: center;
                gap: 14px;
                padding: 14px 18px;
                border-radius: 12px;
                margin-bottom: 8px;
                background: rgba(255,255,255,0.6);
                border: 1px solid var(--border);
                transition: all 0.3s ease;
                animation: slideInLeft 0.4s ease-out;
            }}
            .pipeline-step.completed {{
                border-color: #BBF7D0;
                background: linear-gradient(135deg, rgba(16,185,129,0.04) 0%, rgba(255,255,255,0.8) 100%);
            }}
            .pipeline-step.failed {{
                border-color: #FECACA;
                background: linear-gradient(135deg, rgba(239,68,68,0.04) 0%, rgba(255,255,255,0.8) 100%);
            }}
            .pipeline-step .step-icon {{
                font-size: 1.4rem;
                min-width: 32px;
                text-align: center;
            }}
            .pipeline-step .step-info {{
                flex: 1;
            }}
            .pipeline-step .step-name {{
                font-weight: 700;
                font-size: 0.92rem;
                color: var(--text);
            }}
            .pipeline-step .step-desc {{
                font-size: 0.8rem;
                color: var(--subtext);
                margin-top: 2px;
            }}
            .pipeline-step .step-time {{
                font-size: 0.78rem;
                font-weight: 700;
                color: var(--primary);
                white-space: nowrap;
            }}
            .pipeline-step .step-badge {{
                display: inline-flex;
                align-items: center;
                font-size: 0.72rem;
                font-weight: 700;
                padding: 3px 8px;
                border-radius: 6px;
            }}
            .pipeline-step .step-badge.success {{
                background: #DCFCE7;
                color: #166534;
            }}
            .pipeline-step .step-badge.error {{
                background: #FEE2E2;
                color: #991B1B;
            }}

            /* ─── Grade Badge ──────────────────────── */

            .grade-badge {{
                display: inline-flex;
                align-items: center;
                justify-content: center;
                width: 64px;
                height: 64px;
                border-radius: 16px;
                font-size: 1.6rem;
                font-weight: 900;
                color: #FFFFFF;
                box-shadow: 0 8px 24px rgba(0,0,0,0.15);
                animation: countUp 0.6s ease-out;
            }}
            .grade-badge.grade-a {{ background: linear-gradient(135deg, #10B981, #059669); }}
            .grade-badge.grade-b {{ background: linear-gradient(135deg, #3B82F6, #2563EB); }}
            .grade-badge.grade-c {{ background: linear-gradient(135deg, #F59E0B, #D97706); }}
            .grade-badge.grade-d {{ background: linear-gradient(135deg, #F97316, #EA580C); }}
            .grade-badge.grade-f {{ background: linear-gradient(135deg, #EF4444, #DC2626); }}

            /* ─── Progress Bars ────────────────────── */

            .score-bar-container {{
                background: #F1F5F9;
                border-radius: 8px;
                height: 10px;
                overflow: hidden;
                margin: 6px 0;
            }}
            .score-bar {{
                height: 100%;
                border-radius: 8px;
                transition: width 1s ease-out;
                background: linear-gradient(90deg, var(--primary), #EC4899);
            }}
            .score-bar.green {{ background: linear-gradient(90deg, #10B981, #34D399); }}
            .score-bar.blue {{ background: linear-gradient(90deg, #3B82F6, #60A5FA); }}
            .score-bar.amber {{ background: linear-gradient(90deg, #F59E0B, #FBBF24); }}
            .score-bar.red {{ background: linear-gradient(90deg, #EF4444, #F87171); }}

            /* ─── Activity Timeline ────────────────── */

            .timeline-item {{
                display: flex;
                gap: 12px;
                padding: 12px 0;
                border-bottom: 1px solid #F1F5F9;
                animation: fadeIn 0.4s ease-out;
            }}
            .timeline-item:last-child {{ border-bottom: none; }}
            .timeline-dot {{
                width: 10px;
                height: 10px;
                border-radius: 50%;
                background: var(--primary);
                margin-top: 5px;
                flex-shrink: 0;
            }}
            .timeline-dot.upload {{ background: #3B82F6; }}
            .timeline-dot.batch {{ background: #F59E0B; }}
            .timeline-dot.rag_reset {{ background: #EF4444; }}
            .timeline-content {{
                flex: 1;
            }}
            .timeline-summary {{
                font-size: 0.88rem;
                color: var(--text);
                line-height: 1.4;
            }}
            .timeline-time {{
                font-size: 0.75rem;
                color: var(--subtext);
                margin-top: 2px;
            }}

            /* ─── Existing Styles (preserved) ──────── */

            .file-row {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 16px;
                border: 1px solid var(--border);
                background: #F8FAFC;
                border-radius: 10px;
                padding: 12px 14px;
                margin-bottom: 10px;
            }}

            .file-name {{
                color: var(--text);
                font-weight: 700;
                overflow-wrap: anywhere;
            }}

            .file-meta {{
                color: var(--subtext);
                font-size: 0.82rem;
                white-space: nowrap;
            }}

            .status-pill {{
                display: inline-flex;
                align-items: center;
                border-radius: 999px;
                background: #EEF2FF;
                color: #3730A3;
                border: 1px solid #C7D2FE;
                padding: 4px 10px;
                font-size: 0.78rem;
                font-weight: 750;
            }}

            .tag {{
                display: inline-block;
                padding: 6px 10px;
                border-radius: 8px;
                margin: 0 6px 6px 0;
                border: 1px solid var(--border);
                background: #F8FAFC;
                color: var(--text);
                font-size: 0.82rem;
                font-weight: 600;
            }}

            .tag.good {{
                background: #F0FDF4;
                border-color: #BBF7D0;
                color: #166534;
            }}

            .tag.warn {{
                background: #FFFBEB;
                border-color: #FDE68A;
                color: #92400E;
            }}

            .tag.info {{
                background: #EFF6FF;
                border-color: #BFDBFE;
                color: #1E40AF;
            }}

            .soft-callout {{
                background: #F8FAFC;
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 16px;
                color: var(--subtext);
                line-height: 1.55;
            }}

            .stButton > button {{
                height: 48px;
                width: 100%;
                border-radius: 10px;
                border: 1px solid var(--primary);
                background: var(--primary);
                color: #FFFFFF;
                font-weight: 800;
                box-shadow: 0 8px 18px rgba(99,102,241,0.22);
                transition: all 160ms ease;
            }}

            .stButton > button:hover {{
                background: var(--primary-dark);
                border-color: var(--primary-dark);
                color: #FFFFFF;
                transform: translateY(-1px);
                box-shadow: 0 12px 24px rgba(99,102,241,0.28);
            }}

            .stTextArea textarea,
            .stTextInput input,
            .stSelectbox [data-baseweb="select"] > div,
            .stFileUploader [data-testid="stFileUploaderDropzone"] {{
                border-radius: 10px;
                border-color: var(--border);
            }}

            .stTextArea textarea:focus,
            .stTextInput input:focus {{
                border-color: var(--primary) !important;
                box-shadow: 0 0 0 3px rgba(99,102,241,0.14) !important;
            }}

            .stTextArea textarea {{
                min-height: 120px !important;
            }}

            label, .stMarkdown p {{
                color: var(--text);
            }}

            div[data-testid="stDataFrame"] {{
                border: 1px solid var(--border);
                border-radius: 12px;
                overflow: hidden;
            }}

            .stAlert {{
                border-radius: 12px;
                border: 1px solid var(--border);
            }}

            /* Make sidebar header appear at the very top using CSS flex order */
            [data-testid="stSidebarContent"] {{
                display: flex;
                flex-direction: column;
            }}
            div.stMarkdown:has(#sidebar-header-wrapper) {{
                order: -1;
                margin-top: -16px;
                padding-left: 8px;
            }}

            /* ─── Section Divider ──────────────────── */
            .section-divider {{
                border: 0;
                height: 1px;
                background: linear-gradient(90deg, transparent, var(--border), transparent);
                margin: 32px 0;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )
