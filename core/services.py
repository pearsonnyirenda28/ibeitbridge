"""
Predictive text 'memory' -- learns commonly-used phrases from what people
write in minutes/resolutions/notes so the system can suggest completions.
See core/models.py::TextMemory for the model and design reasoning (shared
system-wide vocabulary, not per-user).

Performance note: the suggestion box matches what you've typed against the
START of remembered phrases, and the JS sends the current *sentence* so far.
That means only sentence-initial phrases can ever match -- so that's all
that's stored (the full sentence + its first 4..8 words), written in a
handful of batched queries. The old version stored every 4-8 word window of
every sentence (~5x the rows, mostly unmatchable) with 1-2 queries each.
"""

import re
from collections import Counter

from django.utils import timezone

from .models import TextMemory

MIN_PHRASE_WORDS = 4
MAX_PHRASE_WORDS = 8
CHUNK = 300  # stays well under SQLite's bound-parameter limit


def learn_from_text(text):
    if not text:
        return
    counts = Counter()
    for sentence in _split_sentences(text):
        words = sentence.split()
        if len(words) < MIN_PHRASE_WORDS:
            continue
        full = " ".join(words)
        if 15 <= len(full) <= 300:
            counts[full] += 1          # the whole sentence: the best completion target
        for length in range(MIN_PHRASE_WORDS, min(MAX_PHRASE_WORDS, len(words)) + 1):
            phrase = " ".join(words[:length])
            if phrase != full and 15 <= len(phrase) <= 300:
                counts[phrase] += 1    # shorter sentence-openers
    _store(counts)


def _split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _store(counts):
    phrases = list(counts)
    for i in range(0, len(phrases), CHUNK):
        chunk = phrases[i:i + CHUNK]
        existing = {tm.phrase: tm for tm in TextMemory.objects.filter(phrase__in=chunk)}
        now = timezone.now()
        to_update, to_create = [], []
        for phrase in chunk:
            tm = existing.get(phrase)
            if tm:
                tm.frequency += counts[phrase]
                tm.last_used = now
                to_update.append(tm)
            else:
                to_create.append(TextMemory(phrase=phrase, frequency=counts[phrase]))
        if to_update:
            TextMemory.objects.bulk_update(to_update, ["frequency", "last_used"], batch_size=100)
        if to_create:
            TextMemory.objects.bulk_create(to_create, ignore_conflicts=True, batch_size=200)


def suggest_completions(prefix, limit=5):
    """Up to `limit` remembered phrases starting with `prefix`, most-used first."""
    prefix = prefix.strip()
    if len(prefix) < 3:
        return []
    return list(
        TextMemory.objects.filter(phrase__istartswith=prefix)
        .exclude(phrase__iexact=prefix)      # nothing to complete if it's already identical
        .order_by("-frequency")
        .values_list("phrase", flat=True)[:limit]
    )
