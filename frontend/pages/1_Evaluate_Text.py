import streamlit as st
import time
from frontend.components.ui import styled_card, render_evaluation_result
from frontend.utils import safe_evaluate_answer

EXAMPLES = {
    "Custom": {"question": "", "model": "", "student": "", "rubric": ""},
    "Photosynthesis": {
        "question": "What is photosynthesis?",
        "model": (
            "Photosynthesis is the process by which green plants convert light energy "
            "into glucose using carbon dioxide and water in chloroplasts. Oxygen is "
            "released as a byproduct."
        ),
        "student": "Plants use sunlight to make food and release oxygen.",
        "rubric": (
            "- Mentions sunlight or light energy\n"
            "- Mentions carbon dioxide and water\n"
            "- Explains glucose or food production\n"
            "- Mentions chloroplasts or chlorophyll\n"
            "- Mentions oxygen release"
        ),
    },
    "Newton's Second Law": {
        "question": "Explain Newton's Second Law of Motion.",
        "model": (
            "Newton's Second Law states that force equals mass times acceleration, F = ma. "
            "Acceleration is directly proportional to net force and inversely proportional to mass."
        ),
        "student": "Newton's second law says F equals ma. More force causes more acceleration.",
        "rubric": (
            "- States F = ma\n"
            "- Defines force, mass, and acceleration\n"
            "- Explains direct proportionality with force\n"
            "- Explains inverse proportionality with mass"
        ),
    },
}

def validate_evaluation_inputs(question: str, model_answer: str, student_answer: str) -> bool:
    if not question.strip() or not model_answer.strip() or not student_answer.strip():
        st.error("Question, model answer, and student answer are required.")
        return False
    return True

import os

left_hero, right_hero = st.columns([2.5, 1], gap="large")

with left_hero:
    st.markdown("<h1 style='margin-bottom: 0;'>Evaluate Text</h1>", unsafe_allow_html=True)
    st.markdown(
        """
        <p style='color: var(--subtext); font-size: 1.05rem; margin-top: 10px; line-height: 1.6;'>
            Welcome to the interactive text grading sandbox! This tool allows you to paste a single student answer and instantly see how the AI evaluates it. 
            <br><br>
            <strong>Use this to:</strong>
            <ul style='color: var(--subtext); font-size: 0.95rem; margin-top: 4px;'>
                <li>Test and tune your grading rubrics before running a large batch.</li>
                <li>See exactly which concepts the student missed.</li>
                <li>Generate actionable feedback to help the student improve.</li>
            </ul>
        </p>
        """, 
        unsafe_allow_html=True
    )

with right_hero:
    image_path = os.path.join(os.path.dirname(__file__), "..", "assets", "text_eval.png")
    if os.path.exists(image_path):
        st.image(image_path, use_container_width=True)

with styled_card("🧪 Evaluation Setup", "Score a single student answer with a rubric-aware evaluator."):
    example_name = st.selectbox("Example", list(EXAMPLES.keys()))
    example = EXAMPLES[example_name]

left, right = st.columns([1, 1], gap="large")
with left:
    with styled_card("📘 Question", "The exact prompt given to the learner."):
        question = st.text_area("Question", value=example["question"], height=125, label_visibility="collapsed")
    with styled_card("🧠 Model Answer", "The ideal answer or reference solution."):
        model_answer = st.text_area("Model answer", value=example["model"], height=145, label_visibility="collapsed")
with right:
    with styled_card("✍️ Student Answer", "The submitted response to evaluate."):
        student_answer = st.text_area("Student answer", value=example["student"], height=145, label_visibility="collapsed")
    with styled_card("📊 Rubric", "Criteria used for structured scoring."):
        rubric = st.text_area("Rubric", value=example["rubric"], height=125, label_visibility="collapsed")

with styled_card("🚀 Action", "Run the evaluator and generate a polished scoring report."):
    run = st.button("🚀 Evaluate Answer", type="primary", use_container_width=True)

if run:
    if validate_evaluation_inputs(question, model_answer, student_answer):
        with st.spinner("Evaluating answer..."):
            started = time.time()
            result = safe_evaluate_answer(
                question=question,
                model_answer=model_answer,
                student_answer=student_answer,
                rubric=rubric,
                api_key=st.session_state.get("api_key"),
            )
            elapsed = time.time() - started
        render_evaluation_result(result, elapsed=elapsed)
