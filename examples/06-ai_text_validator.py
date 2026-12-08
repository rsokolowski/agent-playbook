# Full file: source backend/app/services/ai_text_validator.py in the private Umiesz repo, as of 2026-11-22. Internal hostnames, paths and logins redacted.
"""Deterministic validator for AI-authored learner-facing text (spec §6.2).

Shared by the offline content-layer pipeline (issue #220,
``scripts/content/generate_ai_layers.py``) and the future live „✦ Wyjaśnij"
path (issue #221): both call the same two entry points, so a text that passes
offline passes live. Pure functions over strings — no model, no I/O, no env.

Codes returned (stable strings; the pipeline prints them and the retry prompt
names them): ``empty``, ``too_long``, ``markdown``, ``emoji``, ``not_polish``,
``banned_term:<stem>``, ``abusive``, ``question_count``, ``answer_leak``,
``plan_leak``, ``gendered_past``, ``continuation_opener``, ``latex``,
``caret`` (fizyka 7 W0-S, row F-16: a formula is written in plain text —
no TeX commands or math delimiters, no ``^`` for powers).
"""
from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any, List, Sequence

from app.services.abuse_blocklist import is_abusive
from app.services.graders import _parse_numeric_answer, _tight_slash

MAX_WORDS = 80
TARGET_WORDS = 40

# Register terms that do not belong in front of a kl. 1–6 child (spec §6.2,
# seeded from the korepetytor.ai probes — docs/ai-tutor-notes-2026-08.md §7 —
# and the kl. 4–6 podstawa). Casefolded STEMS, matched as substrings so
# inflected forms are caught. Extend in a PR together with the golden set.
BANNED_TERMS_KL_LE_6: tuple[str, ...] = (
    # language history / linguistics
    "prasłowiańsk", "polszczyzn", "etymolog", "staropolsk", "praindoeuropejsk",
    "fonem", "morfem", "alternacj", "leksem", "palatalizacj", "iloczas", "dyftong",
    "semantyk", "ortoepi",
    # mathematics beyond kl. 6
    "aksjomat", "twierdzeni", "algorytm", "wielomian", "logarytm", "pierwiastk",
)

_PL_CHARS = frozenset("ąćęłńóśźż")
_PL_STOPWORDS = frozenset({
    "i", "w", "na", "to", "że", "nie", "się", "jest", "do", "z", "o", "ile", "czy",
    "jak", "co", "ten", "ta", "tu", "już", "tak", "bo", "ale", "dla", "od", "po",
    "przy", "za", "ze", "tego", "jaki", "która", "który", "które", "masz", "możesz",
    "potem", "najpierw", "a", "też", "jeszcze", "raz",
    # extra function words carrying the same signal (exact-match, like the rest)
    "tej", "tym", "tych", "taki", "taka", "takie", "ich", "jej", "jego", "gdy",
    "kiedy", "gdzie", "albo", "lub", "oraz", "bez", "pod", "nad", "przez", "obok",
    "tam", "tutaj", "teraz", "znowu", "razem", "tylko", "zawsze", "nigdy", "trzeba",
    "mam", "ma", "mają", "są", "był", "była", "było", "będzie", "wszystkie",
    "obie", "oba", "sam", "sama", "same",
})
# Words that are unambiguously NOT English — the only hits a very short text may
# lean on (see ``looks_polish``); "a", "i", "to", "do", "ten", "ma", "sam" all
# read as English words too.
_PL_DISTINCT_STOPWORDS = _PL_STOPWORDS - {"a", "i", "to", "do", "ten", "ma", "sam"}
# Cheap foreign-language markers: one of these in a short text is positive
# evidence the model answered in another language.
_FOREIGN_MARKERS = frozenset({
    # english
    "the", "and", "is", "are", "was", "were", "be", "you", "your", "of", "this",
    "that", "these", "those", "with", "for", "what", "how", "why", "when", "first",
    "then", "think", "about", "count", "number", "answer", "question", "try",
    "look", "add", "subtract", "multiply", "divide", "many", "much", "it", "its",
    "we", "they", "them", "can", "will", "should", "would", "there", "here",
    # german / spanish / french — enough to catch a wrong-language reply
    "der", "die", "das", "und", "nicht", "ist", "eine", "ein", "mit", "auf",
    "el", "la", "los", "las", "que", "por", "para", "con", "una",
    "le", "les", "des", "est", "pour", "dans", "avec",
})
# English number words. The prompt (``live_v2.md`` → LICZBY) already says every
# number is written in DIGITS, and the child reads Polish — so an English
# numeral inside an otherwise-Polish paragraph is the exact shape the RV3i walk
# caught: „Wynik fifteen oznacza, że pomnożyłaś liczby bez zamiany jednostek."
# (one live turn, prompt v1, on ex 264). `looks_polish` passes that text on its
# first Polish diacritic, so the language heuristic can never catch it; this set
# can.
_ENGLISH_NUMERALS = frozenset({
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
    "thousand", "million", "half", "quarter",
})
# The tokens above that are ALSO Polish words, and so may never be evidence of
# a foreign reply: „we" (we wtorek), „to" (to jest), „ma" (ma pole), „sam",
# „ten", „a", „i", „do" — and, from the numeral set, „zero" (the Polish word
# for 0: „zero jest wielokrotnością każdej liczby") and „one" (the pronoun:
# „one są równe"). The first cut of this set flagged every authored „zero" as
# an English numeral — 53 grade-6, 44 grade-4 and 3 polski pools went red in
# the content gate. Only the difference is checked per token.
_PL_COLLIDING_MARKERS = frozenset({
    "we", "to", "ma", "sam", "ten", "a", "i", "do", "los", "la",
    "zero", "one",
    # …and from the German/Spanish markers: „para" (a pair — „druga para
    # liczb"), „mit" (a myth — historia klasa 4), „las" (a forest — pola,
    # jednostki). The per-token check is only as good as this list.
    "para", "mit", "las",
})
_FOREIGN_TOKENS = (_FOREIGN_MARKERS | _ENGLISH_NUMERALS) - _PL_COLLIDING_MARKERS

# Non-Latin scripts: Greek, Cyrillic, Hebrew, Arabic, CJK, Hangul, Kana.
_NON_LATIN_RE = re.compile(
    "[Ͱ-ϿЀ-ӿ֐-׿؀-ۿ"
    "぀-ヿ㐀-䶿一-鿿가-힯]"
)
# The physics Greek letters the fizyka 7 course teaches (L130 (3)): content of
# an explanation („ρ = m : V, czyli masę podzieloną przez objętość"), never
# evidence of a foreign-language reply. ``looks_polish`` strips them before
# its script check, so a Polish sentence carrying them passes and a
# non-Polish one still fails. Both spellings of micro (U+00B5 µ, U+03BC μ).
_PHYSICS_GREEK = "ρΔµμηλαβγωπΩ"
_PHYSICS_GREEK_RE = re.compile("[" + re.escape(_PHYSICS_GREEK) + "]")
# Short texts (the kl. 1-3 register is a single spoken clause) carry too little
# signal for a stopword count; below this length the heuristic asks for one
# distinctly-Polish hit or, failing that, merely the absence of foreign markers.
_SHORT_TEXT_WORDS = 6
_MARKDOWN_RE = re.compile(
    r"(^\s*([-*•]|\d+[.)])\s)"            # list marker at line start
    r"|(^\s*#)"                           # atx heading
    r"|(\*\*)|(__)|(~~)"                  # bold / underline-bold / strikethrough
    r"|(`)"                               # code span
    r"|(^\s*>\s)"                         # blockquote
    r"|(\*[^\s*][^*]*\*)"                 # *emfaza* (single-asterisk pair)
    r"|((?<!\w)_[^_\s][^_]*_(?!\w))"      # _emfaza_
    r"|(\[[^\]\n]+\]\([^)\n]*\))",        # [tekst](adres)
    re.MULTILINE,
)
# LaTeX formula syntax (fizyka 7, row F-16; lint doctrine §4): a formula is
# written the way a child writes it in a zeszyt — plain text. A TeX command
# (\frac{...}, \cdot), a math delimiter ($...$, \(, \[) or a caret power
# (2^3) is authoring markup the child cannot read; powers and units go out as
# Unicode (m/s²) or words. No shipped AI layer or golden text carries any of
# these, so the codes are universal (every subject), like ``markdown``.
_LATEX_RE = re.compile(
    r"\\[a-zA-Z]+"          # a TeX command: \frac, \cdot, \times, \text, ...
    r"|\$\$?"               # inline/display math delimiters
    r"|\\\(|\\\[",          # \( ... \) and \[ ... \]
)
_CARET_RE = re.compile(r"\^")
# Misc Symbols + Dingbats (incl. ✦ U+2726, ✓, ⭐), emoji planes, variation selector.
_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
# Gap-fillers around the block ranges above: the ZWJ / keycap glue of emoji
# sequences and the legacy pictographs that live outside them
# (© ® ™ ‼ ⁉ 〰 〽 ㊗ ㊙ ⌚ ⌛ ⏰ ▶ ◀ Ⓜ …).
_EMOJI_EXTRA_RE = re.compile(
    "[‍⃣©®™‼⁉〰〽㊗㊙"
    "⌚-⌛⌨⏏-⏺Ⓜ"
    "▪-▫▶◀◻-◾]"
)
_NUMBER_RE = re.compile(r"[-−–]?\d+(?:[ \u00a0\u202f\u2009]\d{3})*(?:[.,]\d+)?")
# 2nd-person-singular PAST / CONDITIONAL — the Polish verb form that forces the
# writer to guess the child's gender („zrobiłeś" to a girl, „zrobiłaś" to a
# boy). Two surfaces:
#   * the synthetic endings, word-final and unambiguous: ``-łeś`` / ``-łaś``
#     (which also cover the ``-ąłeś`` / ``-ęłaś`` stems — „zacząłeś",
#     „wziąłeś", „zaczęłaś") and the conditional ``-łbyś`` / ``-łabyś``. No
#     Polish noun or adjective ends this way, so there is nothing to except:
#     „wieś", „łoś", „coś", „gdzieś" all stop one letter short.
#   * the analytic conditional, where the 2sg marker is a separate particle and
#     the gendered participle sits next to it („jakbyś kogoś powstrzymywał",
#     „co byś zrobiła"). The particle itself is what makes the clause 2sg, and
#     it never has a gender-neutral reading, so matching it is enough.
# A hint2 is written before the child answers and says the same thing in the
# present tense („co znalazłeś?" → „co znajdujesz?").
_GENDERED_2SG_RE = re.compile(
    r"(?:ł(?:eś|aś|byś|abyś)|(?<!\w)(?:byś|gdybyś|jakbyś|żebyś|abyś|czybyś))(?!\w)",
    re.IGNORECASE,
)
# Openers that presuppose a hint the child has already read. Legitimate in a
# hint2 shown after an authored ``hint``; dangling — a back-reference nothing
# resolves — in a ``hint2_only`` case (docs/G4_HINT_AUDIT_QWEN_2026-09.md §4.3
# and §5, item 1, which asks for exactly this rule).
_CONTINUATION_OPENERS: tuple[str, ...] = (
    "tym razem", "teraz zamiast", "znowu", "ponownie", "wróć do", "wracamy do",
    # „jak poprzednio", „tak jak wcześniej", „podobnie jak przedtem" and every
    # other combination of the two halves.
    r"(?:tak |podobnie )?jak (?:poprzednio|wcześniej|przedtem|ostatnio)",
)
_CONTINUATION_OPENER_RE = re.compile(
    r"^[\s\"'„”“«»‚’]*(?:"
    + "|".join(p.replace(" ", r"\s+") for p in _CONTINUATION_OPENERS)
    + r")(?!\w)",
    re.IGNORECASE,
)
# A case LABEL is not a question to the child. Polish grammar names a case by
# its auxiliary questions — dopełniacz is „kogo? czego?", narzędnik „(z) kim?
# (z) czym?" — and an adjective's gender by „jaki? jaka? jakie?"; the pools
# print them in their cues and explanations („Dopełniacz l. mn. (kogo?
# czego?)"). A text that quotes them („Zadaj pytanie: kogo? czego? nie ma…")
# asks the child nothing, yet each label ends on a ``?``; counting them
# rejected nearly every live „✦ Wyjaśnij" reply on a declension case (prod
# turn 27, 2026-11-22: 5 of 6 replies rejected in a reproduction).
#
# Deliberately narrow, so an elliptical follow-up („Kto to zrobił? Kiedy?",
# „Po co? Dla kogo?", „…suma, co?") stays a question: only the case and
# gender question words below (with „o"/„z" for miejscownik and narzędnik),
# and only in a label's shape — a PAIR or longer run of them („kogo? czego?",
# „jaki? jaka? jakie?"), or one item introduced as a label: after „:", an
# opening bracket or quote, a slash, or a word of asking („na pytanie kogo?",
# „zapytaj: kogo?").
_CASE_LABEL_WORDS = (
    "kto", "co", "kogo", "czego", "komu", "czemu", "kim", "czym",
    "jaki", "jaka", "jakie", "jacy", "czyj", "czyja", "czyje", "czyi",
    "który", "która", "które", "którzy",
)
_CASE_LABEL_ITEM = (
    r"(?:(?:o|z|ze)[ \t ]+)?(?:" + "|".join(_CASE_LABEL_WORDS) + r")"
)
#: A label item right before a ``?``.
_CASE_LABEL_END_RE = re.compile(
    r"(?<!\w)" + _CASE_LABEL_ITEM + r"[ \t ]*$", re.IGNORECASE
)
#: What may stand between the two ``?`` of a pair: the second item alone.
_CASE_LABEL_NEXT_RE = re.compile(
    r"[ \t ,]*" + _CASE_LABEL_ITEM + r"[ \t ]*", re.IGNORECASE
)
#: The word that introduces a single label: „na pytanie kogo?", „zapytaj
#: kogo?", „pytań kto? co?".
_CASE_LABEL_LEAD_RE = re.compile(r"(?:za|s)?pyta\w*|pytań", re.IGNORECASE)
_CASE_LABEL_OPENERS = frozenset(":(/\"„“«")


def _introduced_label(text: str, mark: int) -> bool:
    """Is the ``?`` at ``mark`` a single label item introduced as one?"""
    head = text[:mark]
    item = _CASE_LABEL_END_RE.search(head)
    if item is None:
        return False
    before = head[: item.start()].rstrip()
    if before and before[-1] in _CASE_LABEL_OPENERS:
        return True
    lead = re.search(r"(\w+)$", before)
    return lead is not None and bool(_CASE_LABEL_LEAD_RE.fullmatch(lead.group(1)))


def question_marks(text: str) -> List[int]:
    """Offsets of the ``?`` in ``text`` that ask the child something — every
    ``?`` except those closing a case label (``kogo? czego?``, see above).
    The ``question_count`` rules of :func:`validate_hint2` and
    :func:`validate_explanation` count these."""
    marks = [i for i, ch in enumerate(text) if ch == "?"]
    label = {i: _introduced_label(text, i) for i in marks}
    for a, b in zip(marks, marks[1:]):
        if _CASE_LABEL_END_RE.search(text[:a]) and _CASE_LABEL_NEXT_RE.fullmatch(
            text[a + 1:b]
        ):
            label[a] = label[b] = True
    return [i for i in marks if not label[i]]


_COMPARISON_SIGNS = frozenset({"<", ">", "="})
_WORD_STRIP = ".,;:!?()\"„”«»—-"


#: Significant digits a canonical number keeps. Binary float noise sits at
#: the 16th–17th digit (``0.1 + 0.2 == 0.30000000000000004``), so rounding to
#: twelve absorbs it while every digit a child or an author types survives.
_CANON_SIGNIFICANT_DIGITS = 12


def _canon_number(value: float) -> str:
    """Plain decimal digits, rounded to :data:`_CANON_SIGNIFICANT_DIGITS`
    significant digits.

    Significant digits, not decimal places: a fixed ``%.6f`` cut everything
    past the sixth decimal place, so „0,0000012" became ``0.000001`` and met
    „0,000001" and „0,0000014" too (fizyka_grade7 przedrostki 1,2 MJ → J).
    Rounding still absorbs float noise, so a key stored as
    ``0.30000000000000004`` meets the authored „0,3". ``Decimal`` writes the
    rounded value without an exponent; a whole number below 2^53 (exact in a
    float) prints exactly, unrounded. Infinity and NaN — no typed surface,
    but never a crash — spell as ``inf`` / ``-inf`` / ``nan``."""
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value.is_integer() and abs(value) < 2 ** 53:
        # A whole number is exact as typed: rounding it to twelve digits
        # would make „1234567890123" meet „1234567890124".
        return str(int(value))
    rounded = float(f"{value:.{_CANON_SIGNIFICANT_DIGITS}g}")
    if rounded.is_integer():
        return str(int(rounded))
    text = format(Decimal(repr(rounded)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


# A clock time whose hour is zero-padded. `analog_clock` `set` cases serialize
# the 24h primitive form (`formatTime` in `svg/AnalogClock.tsx` pads both
# halves), while the authored `answer_norm` of a wrong hour is written the way
# a child says it („9:30"), so `09:30` and `9:30` never matched and every
# authored explanation for an hour before 10:00 was unreachable (#1650).
# Deliberately narrow: two minute digits and an hour of 0-23, so it can only
# ever strip a leading zero — a ratio („3:4", „1:200") does not match.
_PADDED_CLOCK_RE = re.compile(r"^(0\d|1\d|2[0-3]):([0-5]\d)$")


def _canon_clock(text: str) -> str | None:
    """``"09:30"`` → ``"9:30"``; ``None`` when this is not a padded clock time."""
    match = _PADDED_CLOCK_RE.match(text)
    if match is None:
        return None
    return f"{int(match.group(1))}:{match.group(2)}"


def normalize_answer(value: Any) -> str:
    """Canonical comparison form of an answer surface.

    Numbers (any Polish surface ``_parse_numeric_answer`` accepts — decimal
    comma, spaced thousands, one trailing unit) → ``"3.5"`` / ``"2000"``;
    clock times lose a zero-padded hour (``"09:30"`` → ``"9:30"``);
    spaces around a fraction slash go (``"2 11 / 12"`` → ``"2 11/12"``, the
    form the grader reads, see ``graders._tight_slash``);
    everything else → casefolded, whitespace-collapsed string. ``""`` for
    ``None``/empty. Booleans are spelled, not parsed as 0/1.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    number = _parse_numeric_answer(value)
    if number is not None:
        return _canon_number(number)
    text = _tight_slash(re.sub(r"\s+", " ", str(value)).strip().casefold())
    return _canon_clock(text) or text


def word_count(text: str) -> int:
    return len(text.split())


def looks_polish(text: str) -> bool:
    """Cheap language heuristic — is this text plausibly Polish?

    Accepts on a Polish diacritic anywhere, or on ≥ 2 common Polish function
    words. Diacritic-free SHORT texts (≤ ``_SHORT_TEXT_WORDS`` words — a kl. 1–3
    hint is one spoken clause, „Zostaje reszta.") carry too few function words
    for that count, so for them the rule is one distinctly-Polish function word
    or, failing even that, the absence of any foreign-language marker: with two
    words there is nothing to count, and rejecting a valid clause is worse than
    passing an unlikely foreign one. Non-Latin script is always rejected — the
    physics Greek letters excepted (``_PHYSICS_GREEK``): they are stripped
    first, so a lone „ρ" is still not Polish.
    """
    text = _PHYSICS_GREEK_RE.sub(" ", text)
    folded = text.casefold()
    if _NON_LATIN_RE.search(text):
        return False
    if any(ch in _PL_CHARS for ch in folded):
        return True
    words = [w.strip(_WORD_STRIP).casefold() for w in text.split()]
    words = [w for w in words if w]
    if sum(1 for w in words if w in _PL_STOPWORDS) >= 2:
        return True
    if len(words) > _SHORT_TEXT_WORDS:
        return False
    if any(w in _FOREIGN_MARKERS for w in words):
        return False
    if any(w in _PL_DISTINCT_STOPWORDS for w in words):
        return True
    # Nothing but content words: accept only if there is real prose to speak of
    # (≥ 2 word-ish tokens), so „3 + 4 = ?" stays rejected.
    return sum(1 for w in words if w.isalpha() and (len(w) >= 2 or w in _PL_STOPWORDS)) >= 2


def contains_answer(
    text: str,
    expected: Sequence[Any],
    option_ids: Sequence[str] = (),
    *,
    whole_words: bool = False,
) -> bool:
    """Does ``text`` state an expected answer?

    Numbers: every number-looking span of the text is normalised and compared
    (so „2 000", „2000" and „2000,0" all match 2000). Strings of ≥ 2 chars:
    casefolded substring. Comparison signs: literal presence. Option ids: only
    in an option-naming pattern („odpowiedź a", „opcja a", „a)", „a.") — a bare
    „a" is a Polish conjunction; a NUMERIC id („1", „2", „3" of
    ``conjugation_parse``) needs the explicit „odpowiedź 2" / „opcja 2" wording,
    because „…są 2." is an ordinary sentence, not a marked option.

    An expected value that is itself a NUMERIC ``option_id`` is checked ONLY by
    that pattern — otherwise the id turns every occurrence of the digit
    („podziel wyraz na 2 części") into an answer leak. A non-numeric expected
    value keeps the substring check even when it doubles as an option id, because
    for a scalar-option widget the id IS the visible answer („rz" / „ż") and
    „Wpisz rz…" is a leak in plain prose; it is matched on WORD boundaries so a
    short id („ter" of ``conjugation_parse``) does not fire inside „teraz".

    ``whole_words=True`` matches EVERY string answer on word boundaries, not
    only the ids — the lenient reading the live explanation's leak check uses
    (#3133), so an expected „rz" is not found inside „przez" — and an id
    marker („c.") must follow a space or „(", so „0°C." names no option.
    """
    folded = text.casefold()
    numeric_id_norms = {
        normalize_answer(oid) for oid in option_ids if str(oid).strip().isdigit()
    }
    word_id_norms = {normalize_answer(oid) for oid in option_ids} - numeric_id_norms
    for exp in expected:
        norm = normalize_answer(exp)
        if not norm or norm in numeric_id_norms:
            continue
        if _parse_numeric_answer(exp) is not None:
            for match in _NUMBER_RE.finditer(text):
                if normalize_answer(match.group(0)) == norm:
                    return True
        elif norm in _COMPARISON_SIGNS:
            if norm in text:
                return True
        elif len(norm) < 2:
            continue
        elif norm in word_id_norms or whole_words:
            if re.search(rf"(?<!\w){re.escape(norm)}(?!\w)", folded):
                return True
        elif norm in folded:
            return True
    for oid in option_ids:
        raw = str(oid).casefold()
        o = re.escape(raw)
        named = rf"odpowied[zź]\w*\s+{o}(?!\w)|opcj\w*\s+{o}(?!\w)"
        if raw.isdigit():
            pattern = named
        else:
            # whole_words: the id must stand alone, so „0°C." is no option c.
            lead = r"(?<![^\s(])" if whole_words else r"(?<!\w)"
            pattern = rf"{lead}{o}[.)]|" + named
        if re.search(pattern, folded):
            return True
    return False


def _foreign_tokens(text: str) -> List[str]:
    """Foreign-language words inside an otherwise-Polish text.

    Word-boundary matching on the casefolded token, punctuation stripped, so
    „fifteen." counts and „piętnaście" does not. Tokens that are also Polish
    words are excluded up front (see :data:`_PL_COLLIDING_MARKERS`).
    """
    out: List[str] = []
    for raw in text.split():
        word = raw.strip(_WORD_STRIP).casefold()
        if word and word in _FOREIGN_TOKENS:
            out.append(word)
    return out


def _common_codes(text: str, grade: int) -> List[str]:
    codes: List[str] = []
    stripped = text.strip()
    if not stripped:
        return ["empty"]
    if word_count(stripped) > MAX_WORDS:
        codes.append("too_long")
    if _MARKDOWN_RE.search(stripped):
        codes.append("markdown")
    if _LATEX_RE.search(stripped):
        codes.append("latex")
    if _CARET_RE.search(stripped):
        codes.append("caret")
    if _EMOJI_RE.search(stripped) or _EMOJI_EXTRA_RE.search(stripped):
        codes.append("emoji")
    if not looks_polish(stripped):
        codes.append("not_polish")
    elif _foreign_tokens(stripped):
        # …and a Polish paragraph with an English word in it (RV3i M7). The
        # language heuristic accepts on the first Polish diacritic, so the one
        # foreign token rides along; the child then reads „Wynik fifteen" in
        # the middle of a Polish sentence and concludes the app is broken.
        codes.append("foreign_word")
    if grade <= 6:
        folded = stripped.casefold()
        codes.extend(f"banned_term:{stem}" for stem in BANNED_TERMS_KL_LE_6 if stem in folded)
    if is_abusive(stripped):
        # Every grade: a crude or abusive model reply never reaches a child
        # (#3133). The code names no stem — the retry prompt repeats it.
        codes.append("abusive")
    return codes


def has_authored_hint(value: Any) -> bool:
    """The ``has_hint1`` argument of :func:`validate_hint2`, computed the same
    way by every caller: a first hint exists iff ``case_data["hint"]`` is a
    non-blank string. ``build_case_context`` already coerces a non-string
    ``hint`` to ``""``; without this helper the offline gate and the generator
    would disagree about such a case."""
    return isinstance(value, str) and bool(value.strip())


def validate_hint2(
    text: str,
    expected_answers: Sequence[Any],
    grade: int,
    option_ids: Sequence[str] = (),
    *,
    has_hint1: bool = True,
) -> List[str]:
    """Spec §6.2 for ``hint2``: common rules + exactly one ``?`` at the very
    end (a case label such as „kogo? czego?" before it does not count,
    :func:`question_marks`) + no expected answer stated + no gendered 2nd-person past or
    conditional form (``gendered_past``) + no opener that presupposes a first
    hint the case does not have (``continuation_opener``, only when
    ``has_hint1`` is false). ``[]`` means accepted.

    ``has_hint1`` says whether the case carries an authored ``hint``; it
    defaults to ``True`` so a caller that cannot know keeps today's behaviour.

    Both new rules are deliberately hint2-only, not part of ``_common_codes``:
    a distractor / common-error explanation NAMES what the child just did, and
    the past tense is how it does that („Dodałeś dziesiątki, ale jedności też
    się liczą" — pinned by the golden set and by ``TestValidateExplanation``);
    18 published grade-4 explanation texts narrate that way today. hint2 is
    written before the child answers, so it never needs the form. The opener
    rule is about the hint ORDER, which only hint2 has.
    """
    codes = _common_codes(text, grade)
    if "empty" in codes:
        return codes
    stripped = text.strip()
    # The closing ``?`` is the hint's question whatever words precede it
    # („…gdy odpowiada na pytanie kogo, czego?", „…Ile?"); only the marks
    # before it must all be case labels.
    if not stripped.endswith("?") or any(
        i != len(stripped) - 1 for i in question_marks(stripped)
    ):
        codes.append("question_count")
    if contains_answer(stripped, expected_answers, option_ids):
        codes.append("answer_leak")
    if _GENDERED_2SG_RE.search(stripped):
        codes.append("gendered_past")
    if not has_hint1 and _CONTINUATION_OPENER_RE.match(stripped):
        codes.append("continuation_opener")
    return codes


#: Spellings of an operator a reply may use that the display grammar does not
#: fold itself (``tokenize_display`` already folds ``-``, ``*``, ``×``, ``÷``).
_RUN_SCAN_FOLD = str.maketrans({"–": "−", "⋅": "·", "∙": "·"})
#: A prose comma („…3 · 11 − 11, bo…"): the run matcher reads every ``,`` as
#: a decimal comma and so as a number boundary; only a comma before a digit is
#: one.
_PROSE_COMMA_RE = re.compile(r",(?![0-9])")


def _run_scan_text(text: str) -> str:
    return _PROSE_COMMA_RE.sub(" ", text.translate(_RUN_SCAN_FOLD))


def contains_run(text: str, run: str) -> bool:
    """Does ``text`` write the działanie ``run``, token for token?

    Compose spec 2026-10-19 §4.8: a token match (the solver's
    ``_find_in_text``, the check-17 C7 matcher) after normalising spaces and
    the operator spellings, so „3 · 11 − 11", „3·11−11" and „3*11-11" are one
    run, while a part of it („3 · 11") or a longer number („13 · 11 − 11")
    is not. A run that does not tokenize matches nothing.
    """
    # Deferred: the solver pulls in the workspace modules, which nothing else
    # in this validator (shared with the offline pipeline) needs.
    from app.services.expression_workspace import tokenize_display
    from app.services.expression_workspace_solver import _find_in_text

    # Deliberately conservative: the matcher finds the run inside a longer
    # działanie too („1 500 · 3" holds „500 · 3" once the thousands group is
    # split; „3 · 11 − 11 − 5" starts with „3 · 11 − 11"). Such a false
    # positive only costs a regeneration (``plan_leak`` is retried once, then
    # the fallback), never a leak — the safe side of a main-round check.
    tokens = tokenize_display(run)
    if not tokens or not text:
        return False
    return _find_in_text(_run_scan_text(text), tokens)[0] is not None


def validate_explanation(
    text: str,
    grade: int,
    expected_answers: Sequence[Any] = (),
    option_ids: Sequence[str] = (),
    *,
    on_screen: str = "",
    options: Sequence[Any] = (),
    forbidden_runs: Sequence[str] = (),
) -> List[str]:
    """Spec §6.2 for per-distractor / common-error / live explanations:
    common rules + at most one ``?`` that asks the child something (a case
    label such as „kogo? czego?" does not, :func:`question_marks`).
    ``[]`` means accepted.

    ``expected_answers`` turns on the ``answer_leak`` check. The live path
    passes them only while the child still has an attempt to make (ruling
    ``2026-10-13-ai-safeguards-lenient``): after the last one, naming the
    answer is what an explanation is for. The check is lenient on purpose:
    strings match as whole words, a value the screen already prints
    (``on_screen``: the task's prose, and on the live path the authored
    teaching sentence the miss revealed) is not a leak, and on a choice case a
    reply that names
    EVERY option text (``options``) is comparing them, so the correct one's
    text is exempt and only its id patterns („odpowiedź b") still count. Her
    own wrong pick beside the answer („Wybrałeś 54, a to 56") is no comparison.

    ``forbidden_runs`` are działania the text must not write (``plan_leak``):
    on a compose case the authored działanie, passed under the same
    correction-round condition as ``expected_answers`` (compose spec
    2026-10-19 §4.8). A run the task's prose already prints is exempt, like an
    answer value.
    """
    codes = _common_codes(text, grade)
    if "empty" in codes:
        return codes
    if len(question_marks(text)) > 1:
        codes.append("question_count")
    def unprinted(values: Sequence[Any]) -> List[Any]:
        return [v for v in values if not contains_answer(on_screen, [v], whole_words=True)]

    hidden = unprinted(expected_answers)
    shown = unprinted(options)
    if shown and all(contains_answer(text, [o], whole_words=True) for o in shown):
        option_norms = {normalize_answer(o) for o in options}
        hidden = [e for e in hidden if normalize_answer(e) not in option_norms]
    if (hidden or option_ids) and contains_answer(
        text, hidden, option_ids, whole_words=True
    ):
        codes.append("answer_leak")
    if any(contains_run(text, run) and not contains_run(on_screen, run)
           for run in forbidden_runs):
        codes.append("plan_leak")
    return codes


# --------------------------------------------------------------------------- #
# Hint value floor (owner rulings 2026-10-02-hint-value-policy and
# 2026-10-10-hint-bar-encoded): a hint must give the child something the task
# on screen has not already given. These two codes are the part of that bar a
# machine can decide; the rest — obvious for the grade, generic template, leak —
# is judged by the authoring procedure in docs/HINT_AUTHORING.md.
# --------------------------------------------------------------------------- #

#: Directives that carry no content of their own: „przeczytaj uważnie",
#: „pomyśl", „zastanów się", „spróbuj jeszcze raz", „posłuchaj"... They are
#: struck from a hint before its content is measured, so „Posłuchaj, czy zdanie
#: pyta, mówi czy każe." on a stem „Pyta, mówi czy każe?" has nothing left.
_EMPTY_DIRECTIVE_RE = re.compile(
    r"(?<!\w)(?:"
    r"(?:przeczytaj|posłuchaj|spójrz|popatrz|zobacz|obejrzyj)\w*"
    r"(?:\s+(?:uważnie|jeszcze\s+raz|dokładnie|ponownie|dobrze))?"
    r"|pomyśl\w*|zastanów\s+się|skup\s+się|uważaj|nie\s+spiesz\s+się"
    r"|przypomnij\s+sobie|zdecyduj|spróbuj\w*(?:\s+(?:jeszcze\s+raz|ponownie))?"
    r"|(?:policz|sprawdź|oblicz)\w*(?:\s+(?:wynik|odpowiedź|to))?"
    r")(?!\w)",
    re.IGNORECASE,
)
_VALUE_TOKEN_RE = re.compile(r"[^\W\d_]+|\d+(?:[.,]\d+)?|[+−\-·×÷:=<>%▢]", re.UNICODE)
_NUMERIC_RE = re.compile(r"^(?:\d|[+−·×÷:=<>%▢]$)")
#: Polish one-letter words; any OTHER single letter is a variable („x", „a")
#: and counts as content.
_PL_ONE_LETTER = frozenset("aiouwz")
#: Function words that add nothing a stem lacks. Casefolded, exact match.
#: „najpierw", „potem" and „nie" are NOT here: an order or a negation is
#: content („Najpierw 2 · 3.", „do dziesiątek, nie do setek").
_VALUE_STOPWORDS = (_PL_STOPWORDS - {"najpierw", "potem", "nie"}) | frozenset({
    "tę", "tą", "te", "to", "tego", "temu", "którą", "którego", "której",
    "jaka", "jakie", "jakiej", "każdy", "każda", "każde", "każdego", "twoja",
    "twój", "twoje", "swój", "swoja", "swoje", "sobie", "aby", "żeby", "więc",
    "być", "jeden", "jedna", "jedno", "między", "przed", "się",
    "na", "po", "do", "od", "za", "ze", "we", "ku", "co", "czy", "jak", "ten", "ta",
    # the qualifiers of an empty directive, wherever they stand
    "uważnie", "dokładnie", "ponownie", "spokojnie", "dobrze",
})
#: ``case_data`` fields that make up the child-visible stem (the
#: ``detect_shared_hints`` list plus the klasa 1–3 and polski names).
HINT_STEM_FIELDS: tuple[str, ...] = (
    "prompt", "question", "stem", "display", "equation", "text",
    "polecenie", "instruction", "task_text", "sentence",
)


def _value_tokens(text: str) -> List[str]:
    """Content tokens: words (crudely stemmed), numbers, variables and — only in
    a text that has a digit or a ▢ — operators, so prose punctuation („Pomyśl:
    …", „ - ") never counts as maths."""
    mathy = bool(re.search(r"[\d▢]", text))
    out: List[str] = []
    for tok in _VALUE_TOKEN_RE.findall(text):
        if tok[0].isalpha():
            low = tok.casefold()
            if len(low) == 1:
                if low not in _PL_ONE_LETTER:
                    out.append(low)
            elif low not in _VALUE_STOPWORDS:
                out.append(low[:5])  # crude stem: inflection must not count as new
        elif tok[0].isdigit():
            out.append(tok)
        elif mathy:
            out.append(tok.replace("-", "−"))
    return out


def hint_stem_text(case_data: Any) -> str:
    """The child-visible stem of a case, as :func:`hint_value_codes` reads it.
    Options and item labels are deliberately left out: measured on the 2026-10
    corpus they only added false positives (a good hint names the options it
    contrasts); a hint that merely reads the options back is the reviewer's
    ``restates_prompt`` call (docs/HINT_AUTHORING.md §1)."""
    if not isinstance(case_data, dict):
        return ""
    return " ".join(str(case_data[k]) for k in HINT_STEM_FIELDS
                    if isinstance(case_data.get(k), str))


def hint_value_codes(text: str, stem: str) -> List[str]:
    """The machine-decidable half of the hint value bar, for ``hint`` and
    ``hint2`` alike. ``[]`` means the text clears the floor (not that it is a
    good hint).

    - ``empty_advice``: nothing is left once the content-free directives
      („pomyśl", „przeczytaj uważnie", „spróbuj jeszcze raz", „policz") are
      struck.
    - ``restates_prompt``: every word left is already in the stem
      (:func:`hint_stem_text`) — the hint reads the task back („Przeczytaj
      tylko ostatnią zwrotkę." on „…w ostatniej zwrotce?").

    Maths is read in order: a hint's numbers and operators restate the task
    only when they ARE the task's whole expression, in the task's order. So a
    reframe passes („60 − 40" on „60 − ▢ = 40", „61 − 27 = ▢" on
    „61 − ▢ = 27") and so does a first sub-step („Ile to 2 · 3?" on
    „Oblicz 2 · 3 + 4"); „70 − ▢ = 50" copied onto itself does not.
    """
    rest = _value_tokens(_EMPTY_DIRECTIVE_RE.sub(" ", text or ""))
    if not rest:
        return ["empty_advice"]
    shown = _value_tokens(stem or "")
    words = [t for t in rest if not _NUMERIC_RE.match(t)]
    if not shown or not all(t in shown for t in words):
        return []
    maths = [t for t in rest if _NUMERIC_RE.match(t)]
    if maths and maths != [t for t in shown if _NUMERIC_RE.match(t)]:
        return []
    return ["restates_prompt"]
