from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


from ocr.extractor import OCRPageResult


# Line-start labels: "Q1", "Q.2)", "Question 3:", "Question No. 4", "Ans 5", "Answer 6 -".
QUESTION_MARKER_PATTERN = re.compile(
    r"(?im)^\s*(?:q(?:uestion)?|ans(?:wer)?)\.?\s*(?:no\.?\s*)?(\d{1,3})(?:\s*[).:-]|\s+|$)"
)


@dataclass
class QuestionAnswer:
    question_id: str
    answer: str = ""
    source_pages: set[int] = field(default_factory=set)

    def append_text(self, text: str, page_number: int) -> None:
        cleaned_text = _normalize_answer_text(text)
        if not cleaned_text:
            return

        self.answer = f"{self.answer}\n{cleaned_text}".strip()
        self.source_pages.add(page_number)

    def to_dict(self) -> dict[str, object]:
        return {
            "question_id": self.question_id,
            "answer": self.answer,
            "source_pages": sorted(self.source_pages),
        }


def split_pages_into_questions(
    pages: list[OCRPageResult],
    include_unlabeled: bool = False,
) -> list[QuestionAnswer]:
    """
    Split OCR page text into Q1/Q2-style answer groups.

    Text before the first question marker can be optionally returned as
    "unlabeled". Text on later pages with no marker is treated as a continuation
    of the most recent question.
    """
    questions: list[QuestionAnswer] = []
    current_question: Optional[QuestionAnswer] = None

    for page in sorted(pages, key=lambda item: item.page_number):
        page_text = page.text.strip()
        if not page_text:
            continue

        matches = list(QUESTION_MARKER_PATTERN.finditer(page_text))
        if not matches:
            if current_question is not None:
                current_question.append_text(page_text, page.page_number)
            elif include_unlabeled:
                current_question = QuestionAnswer(question_id="unlabeled")
                current_question.append_text(page_text, page.page_number)
                questions.append(current_question)
            continue

        leading_text = page_text[: matches[0].start()].strip()
        if leading_text:
            if current_question is not None:
                current_question.append_text(leading_text, page.page_number)
            elif include_unlabeled:
                current_question = QuestionAnswer(question_id="unlabeled")
                current_question.append_text(leading_text, page.page_number)
                questions.append(current_question)

        for index, match in enumerate(matches):
            next_start = matches[index + 1].start() if index + 1 < len(matches) else len(page_text)
            question_number = int(match.group(1))
            question_id = f"Q{question_number}"
            answer_text = page_text[match.end():next_start]

            current_question = QuestionAnswer(question_id=question_id)
            current_question.append_text(answer_text, page.page_number)
            questions.append(current_question)

    return questions


def split_text_into_questions(text: str) -> list[QuestionAnswer]:
    return split_pages_into_questions([OCRPageResult(page_number=1, text=text)])


def _normalize_answer_text(text: str) -> str:
    lines = (line.strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)
