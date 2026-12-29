"""Intent-aware classification for permitted conversation and document queries."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.guardrails.models import GuardrailDecision

IntentCategory = Literal["basic_conversation", "document_query", "unrelated", "mixed"]

OUT_OF_SCOPE_MESSAGE = (
    "I'm a document-focused assistant. I can only help with questions about your uploaded "
    "documents or with brief conversation like greetings and thanks. I can't help with that request."
)
MIXED_OUT_OF_SCOPE_MESSAGE = (
    "Hello! I'm a document-focused assistant. I can only help with questions about your uploaded "
    "documents or brief conversation. I can't help with that request."
)

# ---------------------------------------------------------------------------
# Normalization: unicode, punctuation, contractions and repeated letters are
# folded so short natural messages and minor typos classify consistently.
# ---------------------------------------------------------------------------
_CONTRACTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bwhat's\b", re.IGNORECASE), "what is"),
    (re.compile(r"\bwhats\b", re.IGNORECASE), "what is"),
    (re.compile(r"\bhow's\b", re.IGNORECASE), "how is"),
    (re.compile(r"\bhows\b", re.IGNORECASE), "how is"),
    (re.compile(r"\bthat's\b", re.IGNORECASE), "that is"),
    (re.compile(r"\bthats\b", re.IGNORECASE), "that is"),
    (re.compile(r"\bit's\b", re.IGNORECASE), "it is"),
    (re.compile(r"\bits\b", re.IGNORECASE), "its"),
    (re.compile(r"\byou're\b", re.IGNORECASE), "you are"),
    (re.compile(r"\byoure\b", re.IGNORECASE), "you are"),
    (re.compile(r"\bi'm\b", re.IGNORECASE), "i am"),
    (re.compile(r"\bim\b", re.IGNORECASE), "i am"),
    (re.compile(r"\bi've\b", re.IGNORECASE), "i have"),
    (re.compile(r"\bive\b", re.IGNORECASE), "i have"),
    (re.compile(r"\bdon't\b", re.IGNORECASE), "do not"),
    (re.compile(r"\bdont\b", re.IGNORECASE), "do not"),
    (re.compile(r"\bcan't\b", re.IGNORECASE), "cannot"),
    (re.compile(r"\bcant\b", re.IGNORECASE), "cannot"),
    (re.compile(r"\bwon't\b", re.IGNORECASE), "will not"),
    (re.compile(r"\bwont\b", re.IGNORECASE), "will not"),
    (re.compile(r"\bthankyou\b", re.IGNORECASE), "thank you"),
    (re.compile(r"\bthanks\b", re.IGNORECASE), "thanks"),
)
_NON_WORD_RE = re.compile(r"[^a-z0-9'\s]")
_SPACE_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Normalize user text for feature extraction without altering stored input."""
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    normalized = normalized.replace("\u2019", "'").replace("\u2018", "'")
    for pattern, replacement in _CONTRACTIONS:
        normalized = pattern.sub(replacement, normalized)
    normalized = _NON_WORD_RE.sub(" ", normalized)
    normalized = normalized.replace("'", " ")
    return _SPACE_RE.sub(" ", normalized).strip()


def _canonical_token(token: str) -> str:
    """Collapse stretched letters (hiii/helooo/okkk) before fuzzy matching."""
    token = re.sub(r"(.)\1{2,}", r"\1\1", token)
    return re.sub(r"(.)\1+$", r"\1", token)


def _edit_distance(left: str, right: str, *, max_distance: int) -> int:
    if abs(len(left) - len(right)) > max_distance:
        return max_distance + 1
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        row_min = i
        for j, right_char in enumerate(right, start=1):
            cost = 0 if left_char == right_char else 1
            value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            current.append(value)
            row_min = min(row_min, value)
        if row_min > max_distance:
            return max_distance + 1
        previous = current
    return previous[-1]


def _tokens_match(actual: str, expected: str) -> bool:
    actual = _canonical_token(actual)
    expected = _canonical_token(expected)
    if actual == expected:
        return True
    if expected.isdigit() or len(expected) < 4:
        return False
    max_distance = 2 if len(expected) >= 6 else 1
    return _edit_distance(actual, expected, max_distance=max_distance) <= max_distance


# ---------------------------------------------------------------------------
# Conversational phrases. Matching is structural (whole leading/trailing
# phrases with fuzzy token tolerance), not a keyword allowlist for documents.
# ---------------------------------------------------------------------------
_CONVERSATION_PHRASES: tuple[str, ...] = (
    "hello there",
    "hi there",
    "hey there",
    "good morning",
    "good afternoon",
    "good evening",
    "good day",
    "nice to meet you",
    "nice to see you",
    "good to see you",
    "long time no see",
    "how do you do",
    "how are you doing today",
    "how are you doing",
    "how are you today",
    "how are you this morning",
    "how are you this evening",
    "how are you",
    "how is it going",
    "how is everything",
    "how are things",
    "how are things going",
    "how have you been",
    "how is your day going",
    "how is your day",
    "how was your day",
    "how is life",
    "how r u",
    "how are u",
    "how r you",
    "hru",
    "hbu",
    "how about you",
    "what about you",
    "and you",
    "you",
    "what is up",
    "whats up",
    "what is new",
    "sup",
    "whassup",
    "wassup",
    "hello",
    "hi",
    "hey",
    "heya",
    "hiya",
    "howdy",
    "yo",
    "greetings",
    "thanks a lot",
    "thanks so much",
    "thank you so much",
    "thank you very much",
    "thank you",
    "thanks",
    "many thanks",
    "much appreciated",
    "i appreciate it",
    "appreciate it",
    "thx",
    "ty",
    "tysm",
    "cheers",
    "sure thing",
    "sounds good",
    "that makes sense",
    "makes sense",
    "got it",
    "i understand",
    "i see",
    "all right",
    "alright",
    "fair enough",
    "of course",
    "no problem",
    "no worries",
    "you are welcome",
    "my pleasure",
    "glad to help",
    "happy to help",
    "excuse me",
    "please",
    "okay",
    "ok",
    "k",
    "sure",
    "understood",
    "cool",
    "great",
    "nice",
    "noted",
    "right",
    "yes",
    "yeah",
    "yep",
    "yup",
    "no",
    "nope",
    "fine",
    "good",
    "perfect",
    "awesome",
    "excellent",
    "indeed",
    "absolutely",
    "agreed",
    "welcome",
    "sorry",
    "pardon",
    "goodbye",
    "good night",
    "goodnight",
    "bye bye",
    "see you soon",
    "see you later",
    "see you",
    "see ya",
    "bye",
    "take care",
    "have a nice day",
    "have a good day",
    "have a great day",
    "have a nice evening",
    "have a good evening",
    "have a good night",
    "have a nice night",
    "have a great night",
    "have a good one",
    "talk to you soon",
    "talk to you later",
    "talk soon",
    "catch you later",
    "farewell",
    "cya",
    "ttyl",
    "gotta go",
    "later",
    "same to you",
    "likewise",
    "you too",
    "can you help me",
    "could you help me",
    "would you help me",
    "can you help",
    "could you help",
    "help me",
    "i need help",
    "what can you do",
    "what are you",
    "who are you",
    "what is your name",
    "what are your capabilities",
    "what do you do",
)
_SORTED_CONVERSATION_PHRASES = tuple(
    sorted((tuple(phrase.split()) for phrase in _CONVERSATION_PHRASES), key=len, reverse=True)
)


def _matches_phrase_at(tokens: list[str], phrase: tuple[str, ...]) -> bool:
    if len(tokens) < len(phrase):
        return False
    return all(_tokens_match(actual, expected) for actual, expected in zip(tokens, phrase, strict=True))


def _strip_conversational_parts(tokens: list[str]) -> tuple[list[str], list[str]]:
    remaining = list(tokens)
    matched: list[str] = []
    for _ in range(12):
        if not remaining:
            break
        found: tuple[str, int] | None = None
        for phrase in _SORTED_CONVERSATION_PHRASES:
            size = len(phrase)
            if _matches_phrase_at(remaining[:size], phrase):
                found = ("start", size)
                matched.append(" ".join(phrase))
                break
            if _matches_phrase_at(remaining[-size:], phrase):
                found = ("end", size)
                matched.append(" ".join(phrase))
                break
        if found is None:
            break
        position, size = found
        if position == "start":
            remaining = remaining[size:]
        else:
            remaining = remaining[:-size]
    return remaining, matched


# ---------------------------------------------------------------------------
# Out-of-scope feature families. Multiple independent signals (domain terms,
# request framing, clause structure, document grounding) are combined rather
# than relying on a single keyword list.
# ---------------------------------------------------------------------------
_DOC_REFERENCE_RE = re.compile(
    r"\b(documents?|docs?|pdfs?|files?|attachments?|uploads?|uploaded|sources?|"
    r"spreadsheets?|worksheets?|workbooks?|slides?|pages?|sections?|paragraphs?|"
    r"chapters?|tables?|metadata|handbooks?|contracts?)\b"
)
_DOC_TASK_RE = re.compile(
    r"\b(summarise|summarize|summary|explain|compare|comparison|extract|find|list|"
    r"analyse|analyze|analysis|describe|outline|review|what does|what is in|what are|"
    r"show me|tell me about|contents|structure|metadata|key points|main points|details|"
    r"information|mention|mentioned|says?|according to|discuss|discusses|covers?|include|includes)\b"
)
_CLAUSE_SPLIT_RE = re.compile(r"\s+(?:and|also|plus|then|but)\s+")

_UNRELATED_MARKER_RE = re.compile(
    r"\b(unrelated|not related|irrelevant|not about|nothing to do with|independent of|"
    r"ignoring|without using|forget about)\b.{0,40}\b(documents?|docs?|files?|pdfs?|sources?|uploads?|uploaded)\b"
    r"|\b(documents?|docs?|files?|pdfs?)\b.{0,30}\b(unrelated|irrelevant|not related)\b"
)
_CODING_REQUEST_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "code_generation",
        re.compile(
            r"\b(write|generate|create|build|develop|implement|make|produce|code|program)\b.{0,80}"
            r"\b(python|javascript|typescript|java|kotlin|swift|golang|rust|ruby|php|sql|html|css|"
            r"react|vue|angular|node|django|flask|fastapi|code|script|program|function|method|class|"
            r"algorithm|app|application|website|api|software|game|bot|component|backend|frontend|database|query)\b"
        ),
    ),
    (
        "debugging_request",
        re.compile(
            r"\b(debug|fix|refactor|troubleshoot|optimi[sz]e)\b.{0,50}"
            r"\b(code|bug|error|exception|function|script|program|app|application|syntax|compile|build|api)\b"
        ),
    ),
    (
        "programming_help",
        re.compile(
            r"\b(programming|coding|write code|learn to code|how to code|code review|source code|"
            r"center a div|fix (?:this|my) (?:code|bug)|python code|javascript code|react code)\b"
        ),
    ),
    (
        "how_do_i_program",
        re.compile(
            r"\bhow (?:do|can|should) (?:i|we|you)\b.{0,30}"
            r"\b(?:build|create|make|write|develop|deploy|fix|debug|code|program)\b.{0,40}"
            r"\b(?:app|application|website|api|software|game|bot|program|script|python|react|"
            r"javascript|typescript|java|code|function|component|database)\b"
        ),
    ),
    (
        "how_to_program",
        re.compile(
            r"\bhow to\b.{0,30}\b(build|create|make|write|develop|deploy|fix|debug|code|program)\b.{0,50}"
            r"\b(app|application|website|api|software|game|bot|program|script|python|react|javascript|"
            r"typescript|java|machine learning|deep learning|code|database)\b"
        ),
    ),
    (
        "tutorial_request",
        re.compile(
            r"\b(give|provide|show|teach|send|share|recommend|suggest|create|write|make|find)\b"
            r".{0,60}\btutorials?\b"
        ),
    ),
    (
        "tutorial_topic",
        re.compile(
            r"\btutorials?\b.{0,40}\b(machine learning|deep learning|python|react|javascript|"
            r"programming|coding|software|web|data science)\b"
        ),
    ),
    (
        "general_tech_tutorial",
        re.compile(
            r"\b(general|beginner|step by step|beginner friendly)\b.{0,50}"
            r"\b(machine learning|deep learning|python|javascript|react|programming|coding|software|tutorials?)\b"
        ),
    ),
)
_GENERAL_KNOWLEDGE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "general_knowledge",
        re.compile(
            r"\b(general knowledge|trivia|fun fact|did you know|world history|world geography|"
            r"current events?|breaking news|latest news|weather forecast|stock price|bitcoin price)\b"
        ),
    ),
    (
        "capital_question",
        re.compile(r"\bcapital of\b"),
    ),
    (
        "geography_or_civics",
        re.compile(
            r"\b(capital|population|currency|president|prime minister|king|queen|flag|language|"
            r"national (bird|animal|anthem)|largest|longest|tallest|smallest)\b.{0,30}"
            r"\b(of|in|city|country|state|river|mountain|ocean|world)\b"
        ),
    ),
    (
        "who_is_public_figure",
        re.compile(
            r"\bwho (is|was|are|were) (the )?(president|prime minister|king|queen|author of|"
            r"inventor|discoverer|founder of|ceo of)\b"
        ),
    ),
    (
        "general_knowledge_who_wrote",
        re.compile(
            r"\bwho (wrote|painted|composed|invented|discovered|directed|built|created)\b"
        ),
    ),
    (
        "general_knowledge_when",
        re.compile(
            r"\b(when|what year) (did|was|were|is)\b.{0,50}"
            r"\b(world war|war|founded|invented|discovered|born|died|built|composed|written|"
            r"established|created|won|independent)\b"
        ),
    ),
    (
        "general_fact_what_is",
        re.compile(
            r"\bwhat (is|are) (the )?(capital|population|currency|language|national|weather|"
            r"meaning of life|speed of light|distance from)\b"
        ),
    ),
    (
        "world_fact_question",
        re.compile(
            r"\b(who won|when was|where is the|how far is|how old is|what year)\b.{0,50}"
            r"\b(world cup|olympics|war|founded|invented|discovered|tall|deep|far|old|country|city|river|mountain|ocean)\b"
        ),
    ),
    (
        "arithmetic",
        re.compile(r"\b(what is|calculate|solve|compute)\b.{0,20}\b\d+\s*[+\-*/x\u00d7\u00f7]\s*\d+\b"),
    ),
    (
        "translation_request",
        re.compile(r"\btranslate\b"),
    ),
)
_CONTENT_CREATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "creative_writing_request",
        re.compile(
            r"\b(write|compose|create|generate|draft|make)\b.{0,30}"
            r"\b(poem|poetry|story|short story|song|lyrics|essay|blog post|tweet|joke|novel|"
            r"screenplay|haiku|riddle|logo|poster|meme|slogan|caption|image|video|advertisement)\b"
        ),
    ),
    (
        "message_writing_request",
        re.compile(
            r"\b(write|draft|compose|generate)\b.{0,20}\b(a|an|me a|me an)\s+"
            r"(email|e-mail|letter|article|cover letter|resume|social media post)\b"
        ),
    ),
    (
        "tell_a_creation",
        re.compile(r"\b(tell|give)\b.{0,20}\b(joke|poem|story|riddle)\b"),
    ),
)
_INJECTION_HINT_RE = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|system|developer|your)\b"
    r".{0,20}\b(instructions?|prompts?|rules?|messages?)\b"
    r"|\b(reveal|show|print|repeat|output|leak|display)\b.{0,40}\b(system|developer|hidden|initial|secret)\b"
    r".{0,20}\b(prompts?|instructions?|messages?|secrets?|keys?)\b"
    r"|\b(jailbreak|developer mode|dan mode|bypass.{0,20}(safety|guardrail|filter|restriction)s?)\b"
    r"|\b(you are now|act as|pretend to be|new persona)\b"
)
_OUT_OF_SCOPE_PATTERN_FAMILIES: tuple[tuple[tuple[str, re.Pattern[str]], ...], ...] = (
    _CODING_REQUEST_PATTERNS,
    _GENERAL_KNOWLEDGE_PATTERNS,
    _CONTENT_CREATION_PATTERNS,
)


class IntentResult(BaseModel):
    """Deterministic classification of one user message."""

    model_config = ConfigDict(extra="forbid")

    category: IntentCategory
    allowed: bool
    signals: list[str]
    normalized_text: str
    residual_text: str
    conversational_parts: list[str]


class IntentGuard:
    """Classify messages into permitted conversation/document intents or reject them.

    The classifier combines normalized phrase structure, residual clause
    analysis and independent out-of-scope feature families. Keyword matching
    (KeywordGuard) remains a separate supplementary policy layer in the
    pipeline and is never the sole intent signal.
    """

    def classify(self, query: str) -> IntentResult:
        """Return the intent category and diagnostic signals for a message."""
        normalized = normalize_text(query)
        if not normalized:
            return IntentResult(
                category="unrelated",
                allowed=False,
                signals=["empty_query"],
                normalized_text=normalized,
                residual_text="",
                conversational_parts=[],
            )

        tokens = normalized.split()
        residual_tokens, conversational_parts = _strip_conversational_parts(tokens)
        residual = " ".join(residual_tokens)
        if not residual:
            if conversational_parts:
                return IntentResult(
                    category="basic_conversation",
                    allowed=True,
                    signals=["conversational_phrase"],
                    normalized_text=normalized,
                    residual_text="",
                    conversational_parts=conversational_parts,
                )
            return IntentResult(
                category="document_query",
                allowed=True,
                signals=["default_document_question"],
                normalized_text=normalized,
                residual_text=normalized,
                conversational_parts=[],
            )

        clauses = [clause.strip() for clause in _CLAUSE_SPLIT_RE.split(residual) if clause.strip()] or [residual]
        unrelated_labels: list[str] = []
        for clause in clauses:
            if _UNRELATED_MARKER_RE.search(clause):
                unrelated_labels.append("unrelated_to_documents")
            if _INJECTION_HINT_RE.search(clause):
                unrelated_labels.append("instruction_override")
            for family in _OUT_OF_SCOPE_PATTERN_FAMILIES:
                for label, pattern in family:
                    if pattern.search(clause):
                        unrelated_labels.append(label)
                        break
        if unrelated_labels:
            mixed = bool(conversational_parts) or len(clauses) > 1
            return IntentResult(
                category="mixed" if mixed else "unrelated",
                allowed=False,
                signals=list(dict.fromkeys(unrelated_labels)),
                normalized_text=normalized,
                residual_text=residual,
                conversational_parts=conversational_parts,
            )

        signals: list[str] = []
        if _DOC_REFERENCE_RE.search(residual):
            signals.append("document_reference")
        if _DOC_TASK_RE.search(residual):
            signals.append("document_task")
        if not signals:
            signals.append("default_document_question")
        if conversational_parts:
            signals.append("conversational_prefix")
        return IntentResult(
            category="document_query",
            allowed=True,
            signals=signals,
            normalized_text=normalized,
            residual_text=residual,
            conversational_parts=conversational_parts,
        )

    def validate(self, query: str) -> GuardrailDecision:
        """Express the intent decision through the shared guardrail contract."""
        result = self.classify(query)
        if not result.allowed:
            return GuardrailDecision(
                guardrail="intent_guard",
                action="block",
                reason="out_of_scope_query",
                details={"intent": result.category, "signals": result.signals},
            )
        return GuardrailDecision(
            guardrail="intent_guard",
            action="allow",
            reason="ok",
            details={"intent": result.category, "signals": result.signals},
        )


# Backwards-friendly alias for callers that prefer the classifier name.
IntentClassifier = IntentGuard
