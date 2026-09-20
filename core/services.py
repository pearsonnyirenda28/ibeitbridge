"""
Predictive text 'memory' — learns commonly-used phrases from what people
write in minutes/resolutions/notes, so the system can suggest completions
later. See core/models.py::TextMemory for the storage model and the
design reasoning (shared system-wide vocabulary, not per-user).
"""

import re
from django.db.models import F
from .models import TextMemory

# Phrase length window (in words) — short enough to be reusable as a
# completion, long enough to be a meaningful chunk rather than noise
# ("the", "of the", etc. would otherwise dominate by frequency alone).
MIN_PHRASE_WORDS = 4
MAX_PHRASE_WORDS = 8


def learn_from_text(text):
    """Call this after saving a free-text field (resolution clauses,
    live meeting notes) to extract and remember its phrases. Cheap
    enough to run synchronously — this is a handful of dict/DB
    operations on normal-length text, not a heavy NLP job."""
    if not text:
        return

    for sentence in _split_sentences(text):
        words = sentence.split()
        if len(words) < MIN_PHRASE_WORDS:
            continue
        for length in range(MIN_PHRASE_WORDS, min(MAX_PHRASE_WORDS, len(words)) + 1):
            for start in range(0, len(words) - length + 1):
                phrase = " ".join(words[start:start + length]).strip()
                if len(phrase) < 15 or len(phrase) > 300:
                    continue
                _remember(phrase)


def _split_sentences(text):
    # Simple, dependency-free sentence splitter — good enough for this
    # purpose (we're extracting reusable phrase chunks, not doing
    # linguistically precise sentence boundary detection).
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _remember(phrase):
    updated = TextMemory.objects.filter(phrase__iexact=phrase).update(
        frequency=F("frequency") + 1
    )
    if not updated:
        TextMemory.objects.get_or_create(phrase=phrase, defaults={"frequency": 1})


def suggest_completions(prefix, limit=5):
    """Returns up to `limit` remembered phrases starting with `prefix`,
    ranked by frequency (most-used first)."""
    prefix = prefix.strip()
    if len(prefix) < 3:
        return []
    return list(
        TextMemory.objects.filter(phrase__istartswith=prefix)
        .order_by("-frequency")
        .values_list("phrase", flat=True)[:limit]
    )
