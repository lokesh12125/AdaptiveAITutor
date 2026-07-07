import streamlit as st
from frontend.components.ui import card_open, card_close
import os

def render_hero() -> None:
    left, right = st.columns([2.2, 1], gap="large")
    
    with left:
        st.markdown(
            """
            <section class="hero" style="margin-bottom: 0; box-shadow: none; background: transparent; border: none; padding: 0 0 16px 0;">
                <div class="hero-kicker">ExplainGrade-AI Studio</div>
                <h1 style="font-size: 2.8rem; margin-bottom: 16px;">Intelligent Grading, <br><span style="color: var(--primary);">Automated.</span></h1>
                <p style="font-size: 1.1rem; line-height: 1.6; margin-bottom: 24px;">
                    Transform the way you evaluate exams. ExplainGrade-AI seamlessly integrates Optical Character Recognition (OCR), semantic similarity analysis, and dynamic rubrics to process hand-written and typed responses with superhuman precision.
                </p>
                <div style="display: flex; gap: 12px; margin-bottom: 16px;">
                    <span class="tag good">✨ LLM-Powered Feedback</span>
                    <span class="tag good">📚 RAG Context Retrieval</span>
                    <span class="tag good">⚡ Batch Processing</span>
                </div>
            </section>
            """,
            unsafe_allow_html=True,
        )
        
    with right:
        image_path = os.path.join(os.path.dirname(__file__), "assets", "hero.png")
        if os.path.exists(image_path):
            st.image(image_path, use_container_width=True)

def render_landing_copy() -> None:
    st.markdown("<hr style='border: 0; height: 1px; background: var(--border); margin: 10px 0 32px 0;'>", unsafe_allow_html=True)

    # Main intro
    st.markdown(
        """
        <div style="text-align: center; margin-bottom: 36px;">
            <h2 style="color: var(--text); font-size: 2.2rem; margin-bottom: 12px;">🚀 Reimagine How Answers Are Evaluated</h2>
            <p style="color: var(--subtext); font-size: 1.15rem; line-height: 1.7; max-width: 800px; margin: 0 auto;">
                ExplainGrade-AI is a powerful AI-driven platform that evaluates descriptive answers with human-like understanding—instantly, accurately, and consistently.<br><br>
                <strong>Stop spending hours grading. Start getting intelligent insights in seconds.</strong><br><br>
                <span style="color: var(--primary); font-weight: 800; font-size: 1.2rem; letter-spacing: 0.05em;">UPLOAD. EVALUATE. IMPROVE.</span>
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    # Two column features
    col1, col2 = st.columns(2, gap="large")
    
    with col1:
        st.markdown("### ✨ Smart Evaluation, Not Just Scoring")
        st.markdown(
            """
            <p style='color: var(--subtext);'>Traditional systems rely on keyword matching. ExplainGrade-AI understands meaning, concepts, and clarity—just like a real evaluator.</p>
            <ul style='color: var(--subtext); line-height: 1.8;'>
                <li>🧠 Concept-based grading</li>
                <li>📊 Detailed feedback</li>
                <li>🎯 Fair and consistent scoring</li>
            </ul>
            """, 
            unsafe_allow_html=True
        )

        st.markdown("<br>", unsafe_allow_html=True)

        st.markdown("### 💥 Built for Real-World Evaluation")
        st.markdown(
            """
            <p style='color: var(--subtext);'>Unlike basic tools, ExplainGrade-AI is designed for real academic use:</p>
            <ul style='color: var(--subtext); line-height: 1.8;'>
                <li>✔ Works with handwritten and scanned answer sheets</li>
                <li>✔ Uses context-aware AI for accurate grading</li>
                <li>✔ Provides question-wise evaluation for transparency</li>
                <li>✔ Offers explainable scoring, not black-box results</li>
            </ul>
            """, 
            unsafe_allow_html=True
        )

    with col2:
        st.markdown("### 🚀 Everything You Need in One Place")
        st.markdown(
            """
            <ul style='color: var(--subtext); line-height: 1.8;'>
                <li>📄 Upload answers as Text, PDF, or Images</li>
                <li>🤖 Get AI-powered evaluation instantly</li>
                <li>📚 Use teacher-provided materials for accurate grading</li>
                <li>📊 Evaluate multiple answer sheets at once (Batch Mode)</li>
                <li>🧾 Receive clear feedback with missing concepts</li>
            </ul>
            """, 
            unsafe_allow_html=True
        )

        st.markdown("<br>", unsafe_allow_html=True)

        st.markdown("### 🎯 Who Is It For?")
        st.markdown(
            """
            <ul style='color: var(--subtext); line-height: 1.8;'>
                <li>🎓 <strong>Teachers</strong> – Save hours of manual grading and ensure fairness</li>
                <li>🏫 <strong>Institutions</strong> – Standardize evaluation across classrooms</li>
                <li>👨‍🎓 <strong>Students</strong> – Get instant feedback and improve faster</li>
            </ul>
            """, 
            unsafe_allow_html=True
        )

    st.markdown("<br><br>", unsafe_allow_html=True)

    # Results and Why it matters
    col3, col4 = st.columns(2, gap="large")
    
    with col3:
        st.markdown(
            """
            <div class="soft-callout" style="height: 100%;">
                <h4 style="color: var(--text); margin-bottom: 12px;">📊 Results That Matter</h4>
                <p>From hours of manual correction to seconds of intelligent evaluation:</p>
                <ul style="margin-bottom: 0;">
                    <li>⏱ Save 80%+ time in grading</li>
                    <li>📈 Improve consistency and accuracy</li>
                    <li>🎯 Identify knowledge gaps instantly</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col4:
        st.markdown(
            """
            <div class="soft-callout" style="height: 100%;">
                <h4 style="color: var(--text); margin-bottom: 12px;">❤️ Why It Matters</h4>
                <p style="margin-bottom: 0; line-height: 1.6;">
                    Every student deserves fair and consistent evaluation.<br><br>
                    ExplainGrade-AI ensures that answers are judged by understanding—not just words.
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.markdown("<br><br>", unsafe_allow_html=True)

    # CTA
    st.markdown(
        """
        <div style="text-align: center; background: linear-gradient(135deg, #F5F3FF 0%, #EDE9FE 100%); padding: 40px; border-radius: 16px; border: 1px solid var(--primary); box-shadow: 0 8px 32px rgba(139, 92, 246, 0.1);">
            <h2 style="color: var(--primary-dark); margin-bottom: 16px;">🚀 Start Evaluating Smarter Today</h2>
            <p style="color: var(--text); font-size: 1.1rem; margin-bottom: 24px;">
                Experience the future of answer evaluation with AI.<br>
                Upload your answers and get accurate results in seconds.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )
    
    st.markdown("<br>", unsafe_allow_html=True)
    _, btn_col, _ = st.columns([1, 1, 1])
    with btn_col:
        if st.button("👉 Try ExplainGrade-AI Now", key="btn_cta", use_container_width=True, type="primary"):
            st.switch_page("pages/1_Evaluate_Text.py")

def render_about() -> None:
    st.markdown("<h2 style='text-align: center; margin-top: 40px; margin-bottom: 24px;'>Explore Our Tools</h2>", unsafe_allow_html=True)
    cols = st.columns(4, gap="medium")
    
    with cols[0]:
        from frontend.components.ui import card_open, card_close
        card_open("📝 Text Evaluation", "Interactive deep-dive grading.")
        st.markdown("<p style='color: var(--subtext); font-size: 0.9rem;'>Test and tune your rubrics in real-time. Drop in a single text answer and see exactly how the AI scores the response.</p>", unsafe_allow_html=True)
        if st.button("Open Text Eval", key="btn_text", use_container_width=True, type="primary"):
            st.switch_page("pages/1_Evaluate_Text.py")
        card_close()

    with cols[1]:
        card_open("📄 File & Image Processing", "Scan straight from paper.")
        st.markdown("<p style='color: var(--subtext); font-size: 0.9rem;'>Upload an exam sheet or PDF. Our OCR pipeline automatically isolates the text and feeds it into the engine.</p>", unsafe_allow_html=True)
        if st.button("Open File Eval", key="btn_file", use_container_width=True, type="primary"):
            st.switch_page("pages/2_Evaluate_File.py")
        card_close()

    with cols[2]:
        card_open("📦 Enterprise Batching", "Grade hundreds at once.")
        st.markdown("<p style='color: var(--subtext); font-size: 0.9rem;'>Scale up your assessment. Upload bulk CSV files or multiple documents and download an aggregated report.</p>", unsafe_allow_html=True)
        if st.button("Open Batch Eval", key="btn_batch", use_container_width=True, type="primary"):
            st.switch_page("pages/3_Batch_Experiment.py")
        card_close()

    with cols[3]:
        card_open("📚 Teacher Documents", "RAG-powered retrieval.")
        st.markdown("<p style='color: var(--subtext); font-size: 0.9rem;'>Upload reference materials. The AI will extract context and use it as a ground-truth reference for grading.</p>", unsafe_allow_html=True)
        if st.button("Open Documents", key="btn_rag", use_container_width=True, type="primary"):
            st.switch_page("pages/4_Teacher_Documents.py")
        card_close()

render_hero()
render_landing_copy()
render_about()
