"""
utils/preprocessing.py
-----------------------
Text preprocessing utilities for ExplainGrade-AI.
Handles lowercasing, stopword removal, and lemmatization.
"""

import re
import string
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from nltk.stem import WordNetLemmatizer

# Download required NLTK data (safe to call multiple times)
def download_nltk_resources():
    """Download all required NLTK resources silently."""
    resources = [
        ("tokenizers/punkt", "punkt"),
        ("tokenizers/punkt_tab", "punkt_tab"),
        ("corpora/stopwords", "stopwords"),
        ("corpora/wordnet", "wordnet"),
        ("taggers/averaged_perceptron_tagger", "averaged_perceptron_tagger"),
    ]
    for path, pkg in resources:
        # Corpora are often installed as zip archives (e.g. corpora/wordnet.zip),
        # which nltk can read but find("corpora/wordnet") does not match.
        candidates = (path, f"{path}.zip")
        if not any(_resource_exists(candidate) for candidate in candidates):
            nltk.download(pkg, quiet=True)


def _resource_exists(path: str) -> bool:
    try:
        nltk.data.find(path)
        return True
    except LookupError:
        return False

download_nltk_resources()

# Initialize lemmatizer and stopwords
_lemmatizer = WordNetLemmatizer()
_stop_words = set(stopwords.words("english"))

# NLTK loads WordNet lazily on first use, and that loader is not thread-safe:
# concurrent first calls (e.g. answers graded in parallel) crash with
# "'WordNetCorpusReader' object has no attribute '_LazyCorpusLoader__args'".
# Loading it once here, during the (import-locked) module import, avoids that.
try:
    _lemmatizer.lemmatize("warmup")
except LookupError:
    pass


def clean_text(text: str) -> str:
    """
    Basic cleaning: strip extra whitespace and remove special characters.
    """
    text = text.strip()
    # Remove URLs
    text = re.sub(r"http\S+|www\S+", "", text)
    # Remove non-alphabetic characters except spaces
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    # Collapse multiple spaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def lowercase(text: str) -> str:
    """Convert text to lowercase."""
    return text.lower()


def remove_punctuation(text: str) -> str:
    """Remove punctuation from text."""
    return text.translate(str.maketrans("", "", string.punctuation))


def remove_stopwords(tokens: list) -> list:
    """Remove common English stopwords from a token list."""
    return [t for t in tokens if t not in _stop_words]


def lemmatize(tokens: list) -> list:
    """Lemmatize a list of tokens to their base forms."""
    return [_lemmatizer.lemmatize(t) for t in tokens]


def tokenize(text: str) -> list:
    """Tokenize text into words."""
    return word_tokenize(text)


def preprocess(text: str, remove_stops: bool = True, do_lemmatize: bool = True) -> str:
    """
    Full preprocessing pipeline:
      1. Clean text
      2. Lowercase
      3. Remove punctuation
      4. Tokenize
      5. Remove stopwords (optional)
      6. Lemmatize (optional)
      7. Rejoin tokens

    Args:
        text: Raw input string.
        remove_stops: Whether to remove stopwords.
        do_lemmatize: Whether to lemmatize tokens.

    Returns:
        Processed string.
    """
    if not text or not isinstance(text, str):
        return ""

    text = clean_text(text)
    text = lowercase(text)
    text = remove_punctuation(text)
    tokens = tokenize(text)

    if remove_stops:
        tokens = remove_stopwords(tokens)
    if do_lemmatize:
        tokens = lemmatize(tokens)

    return " ".join(tokens)


def preprocess_for_embedding(text: str) -> str:
    """
    Light preprocessing for embedding (keeps more semantic content).
    Only cleans and lowercases — sentence-transformers work better
    with natural language sentences.
    """
    if not text or not isinstance(text, str):
        return ""
    text = clean_text(text)
    text = lowercase(text)
    return text


if __name__ == "__main__":
    sample = "Photosynthesis is the process by which plants convert sunlight into food!"
    print("Original :", sample)
    print("Full Preprocess:", preprocess(sample))
    print("Embed Preprocess:", preprocess_for_embedding(sample))
