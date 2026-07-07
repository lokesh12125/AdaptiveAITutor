import os
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st.set_page_config(
    page_title="ExplainGrade-AI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

from frontend.init import init_page, render_sidebar
init_page()

# Shared sidebar elements across all pages
render_sidebar()

# Define navigation pages
page_home = st.Page("home.py", title="Dashboard", icon="📊", default=True)
page_text = st.Page("pages/1_Evaluate_Text.py", title="Evaluate Text", icon="📝")
page_file = st.Page("pages/2_Evaluate_File.py", title="Evaluate File", icon="📄")
page_batch = st.Page("pages/3_Batch_Experiment.py", title="Batch Experiment", icon="📦")
page_teacher = st.Page("pages/4_Teacher_Documents.py", title="Teacher Documents", icon="📚")

pg = st.navigation([page_home, page_text, page_file, page_batch, page_teacher])
pg.run()
