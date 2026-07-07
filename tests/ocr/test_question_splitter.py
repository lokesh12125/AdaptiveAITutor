from ocr.extractor import OCRPageResult
from ocr.question_splitter import split_pages_into_questions, split_text_into_questions


def test_split_text_into_q1_q2_answers():
    questions = split_text_into_questions(
        """
        Q1 Photosynthesis uses sunlight.
        It produces glucose.

        Q2. Mitochondria release energy.
        """
    )

    assert [question.question_id for question in questions] == ["Q1", "Q2"]
    assert questions[0].answer == "Photosynthesis uses sunlight.\nIt produces glucose."
    assert questions[1].answer == "Mitochondria release energy."


def test_continues_answer_across_pages_until_next_question_marker():
    pages = [
        OCRPageResult(
            page_number=1,
            text="Q1 The answer starts on page one.\nIt has more detail.",
        ),
        OCRPageResult(
            page_number=2,
            text="This is still Q1 after a page break.\nQ2 A new answer begins.",
        ),
        OCRPageResult(
            page_number=3,
            text="This continues Q2 on another page.",
        ),
    ]

    questions = split_pages_into_questions(pages)

    assert [question.question_id for question in questions] == ["Q1", "Q2"]
    assert questions[0].answer == (
        "The answer starts on page one.\n"
        "It has more detail.\n"
        "This is still Q1 after a page break."
    )
    assert questions[0].source_pages == {1, 2}
    assert questions[1].answer == "A new answer begins.\nThis continues Q2 on another page."
    assert questions[1].source_pages == {2, 3}


def test_supports_question_word_marker():
    questions = split_text_into_questions("Question 3: Explain osmosis.\nWater moves.")

    assert len(questions) == 1
    assert questions[0].question_id == "Q3"
    assert questions[0].answer == "Explain osmosis.\nWater moves."
