"""Arabic/Persian script support: encoding detection, shaping and bidirectional reordering.

Why this module is needed
-------------------------
Persian and Arabic subtitles fail in three specific, well-understood ways.  Each is solved
here.

**1. Mojibake from a legacy encoding.**  A great deal of Persian subtitle material in
circulation is Windows-1256 or ISO-8859-6, not UTF-8.  libVLC expects UTF-8 and renders
anything else as garbage.  :func:`detect_encoding` identifies the real encoding and
:func:`transcode_to_utf8` fixes the file.

**2. Unjoined letters.**  Arabic script is cursive: ``س`` ``ل`` ``ا`` ``م`` must appear as a
single connected word.  A renderer without shaping support draws four isolated glyphs.
:func:`shape_arabic` maps each letter onto its correct isolated/initial/medial/final
Unicode presentation form, including the mandatory ``lam-alef`` ligature and the
Persian-specific letters ``پ چ ژ گ ک ی`` that live outside the Arabic Presentation Forms-B
block.

**3. Reversed word order.**  Arabic is written right-to-left, so a renderer without
bidirectional support draws the line backwards.  :func:`reorder_bidi` implements the
subset of UAX #9 that subtitles actually need.

An important design note
------------------------
Modern libVLC builds link FreeType with HarfBuzz and FriBidi and therefore already shape
and reorder correctly.  Applying this module's transformation on top of that would
double-process the text and *break* it — the classic "why does my Persian look worse after
I 'fixed' it" bug.

The correct behaviour, implemented in :mod:`LiveStreamer.subtitles.manager`, is therefore:

* :func:`detect_encoding` and :func:`transcode_to_utf8` run **always** — a legacy encoding
  is never correct for libVLC.
* :func:`shape_arabic` and :func:`reorder_bidi` are **opt-in**, for libVLC builds without
  HarfBuzz/FriBidi, and are also used when generating ASS subtitle files.
"""

from __future__ import annotations

import codecs
import logging
import unicodedata
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "detect_encoding",
    "transcode_to_utf8",
    "shape_arabic",
    "reorder_bidi",
    "prepare_for_renderer",
    "contains_arabic",
    "is_rtl_text",
    "strip_diacritics",
    "to_persian_characters",
    "EncodingDetection",
]

logger = logging.getLogger(__name__)


# ======================================================================================
# Arabic letter joining data
# ======================================================================================
#: Letters that connect on **both** sides (dual-joining).
#:
#: Written as explicit escapes rather than literal text so the table cannot be corrupted by
#: an editor or a copy/paste that silently reorders or normalises Arabic characters.
_DUAL_JOINING = frozenset(
    # Core Arabic dual-joining letters.
    "\u0628\u062a\u062b\u062c\u062d\u062e"      # beh, teh, theh, jeem, hah, khah
    "\u0633\u0634\u0635\u0636\u0637\u0638"      # seen, sheen, sad, dad, tah, zah
    "\u0639\u063a\u0641\u0642\u0643\u0644"      # ain, ghain, feh, qaf, kaf, lam
    "\u0645\u0646\u0647\u064a\u0626"            # meem, noon, heh, yeh, yeh-hamza
    # Persian / Urdu additions.  These are the letters a Persian subtitle depends on.
    "\u067e"  # peh        پ
    "\u0686"  # tcheh      چ
    "\u06a9"  # keheh      ک
    "\u06af"  # gaf        گ
    "\u06cc"  # farsi yeh  ی
    "\u0679"  # tteh       ٹ
    "\u06ba"  # noon ghunna
    "\u06c1"  # heh goal
    "\u06be"  # heh doachashmee
)

#: Letters that connect only to the *preceding* letter (right-joining).
#:
#: These take a final form but never an initial or medial one.  Note that ``dal``, ``reh``
#: and their relatives belong here and **not** in :data:`_DUAL_JOINING` — treating them as
#: dual-joining is a common bug that produces an extra connecting stroke.
_RIGHT_JOINING = frozenset(
    "\u0627\u0622\u0623\u0625"   # alef, alef madda, alef hamza above / below
    "\u0624\u0629"               # waw hamza, teh marbuta
    "\u062f\u0630\u0631\u0632"   # dal, thal, reh, zain
    "\u0648\u0649"               # waw, alef maksura
    "\u0698"                     # jeh        ژ
    "\u0688\u0691"               # ddal, rreh
    "\u06d2\u06d3"               # yeh barree, yeh barree with hamza
)

#: Combining marks and diacritics.  These are *transparent* for joining purposes: a
#: diacritic between two letters must not break their connection.
_TRANSPARENT = frozenset(
    [chr(c) for c in range(0x064B, 0x0660)]
    + [chr(0x0670)]
    + [chr(c) for c in range(0x06D6, 0x06EE)]
    + [chr(0x0653), chr(0x0654), chr(0x0655)]
)

#: Presentation-form tables: ``code point -> (isolated, final, initial, medial)``.
#: ``0`` marks a form that does not exist for that letter.
_ARABIC_FORMS: dict[int, tuple[int, int, int, int]] = {
    # -- Arabic Presentation Forms-B (U+FE70..U+FEFF) --------------------------------
    0x0621: (0xFE80, 0, 0, 0),           # hamza, non-joining
    0x0622: (0xFE81, 0xFE82, 0, 0),      # alef madda
    0x0623: (0xFE83, 0xFE84, 0, 0),      # alef hamza above
    0x0624: (0xFE85, 0xFE86, 0, 0),      # waw hamza above
    0x0625: (0xFE87, 0xFE88, 0, 0),      # alef hamza below
    0x0626: (0xFE89, 0xFE8A, 0xFE8B, 0xFE8C),   # yeh hamza above
    0x0627: (0xFE8D, 0xFE8E, 0, 0),      # alef
    0x0628: (0xFE8F, 0xFE90, 0xFE91, 0xFE92),
    0x0629: (0xFE93, 0xFE94, 0, 0),      # teh marbuta
    0x062A: (0xFE95, 0xFE96, 0xFE97, 0xFE98),
    0x062B: (0xFE99, 0xFE9A, 0xFE9B, 0xFE9C),
    0x062C: (0xFE9D, 0xFE9E, 0xFE9F, 0xFEA0),
    0x062D: (0xFEA1, 0xFEA2, 0xFEA3, 0xFEA4),
    0x062E: (0xFEA5, 0xFEA6, 0xFEA7, 0xFEA8),
    0x062F: (0xFEA9, 0xFEAA, 0, 0),      # dal
    0x0630: (0xFEAB, 0xFEAC, 0, 0),      # thal
    0x0631: (0xFEAD, 0xFEAE, 0, 0),      # reh
    0x0632: (0xFEAF, 0xFEB0, 0, 0),      # zain
    0x0633: (0xFEB1, 0xFEB2, 0xFEB3, 0xFEB4),
    0x0634: (0xFEB5, 0xFEB6, 0xFEB7, 0xFEB8),
    0x0635: (0xFEB9, 0xFEBA, 0xFEBB, 0xFEBC),
    0x0636: (0xFEBD, 0xFEBE, 0xFEBF, 0xFEC0),
    0x0637: (0xFEC1, 0xFEC2, 0xFEC3, 0xFEC4),
    0x0638: (0xFEC5, 0xFEC6, 0xFEC7, 0xFEC8),
    0x0639: (0xFEC9, 0xFECA, 0xFECB, 0xFECC),
    0x063A: (0xFECD, 0xFECE, 0xFECF, 0xFED0),
    0x0641: (0xFED1, 0xFED2, 0xFED3, 0xFED4),
    0x0642: (0xFED5, 0xFED6, 0xFED7, 0xFED8),
    0x0643: (0xFED9, 0xFEDA, 0xFEDB, 0xFEDC),   # Arabic kaf
    0x0644: (0xFEDD, 0xFEDE, 0xFEDF, 0xFEE0),   # lam
    0x0645: (0xFEE1, 0xFEE2, 0xFEE3, 0xFEE4),
    0x0646: (0xFEE5, 0xFEE6, 0xFEE7, 0xFEE8),
    0x0647: (0xFEE9, 0xFEEA, 0xFEEB, 0xFEEC),
    0x0648: (0xFEED, 0xFEEE, 0, 0),      # waw
    0x0649: (0xFEEF, 0xFEF0, 0, 0),      # alef maksura
    0x064A: (0xFEF1, 0xFEF2, 0xFEF3, 0xFEF4),   # Arabic yeh
    # -- Arabic Presentation Forms-A: the Persian-specific letters ------------------
    # These are the letters a Persian subtitle depends on, and they are absent from the
    # Forms-B block, which is exactly why naive shaping implementations break them.
    0x0679: (0xFB66, 0xFB67, 0xFB68, 0xFB69),   # tteh
    0x067E: (0xFB56, 0xFB57, 0xFB58, 0xFB59),   # peh  پ
    0x0686: (0xFB7A, 0xFB7B, 0xFB7C, 0xFB7D),   # tcheh چ
    0x0688: (0xFB88, 0xFB89, 0, 0),             # ddal
    0x0691: (0xFB8C, 0xFB8D, 0, 0),             # rreh
    0x0698: (0xFB8A, 0xFB8B, 0, 0),             # jeh ژ
    0x06A9: (0xFB8E, 0xFB8F, 0xFB90, 0xFB91),   # keheh ک
    0x06AF: (0xFB92, 0xFB93, 0xFB94, 0xFB95),   # gaf گ
    0x06BA: (0xFB9E, 0xFB9F, 0, 0),             # noon ghunna
    0x06BE: (0xFBAA, 0xFBAB, 0xFBAC, 0xFBAD),   # heh doachashmee
    0x06C1: (0xFBA6, 0xFBA7, 0xFBA8, 0xFBA9),   # heh goal
    0x06CC: (0xFBFC, 0xFBFD, 0xFBFE, 0xFBFF),   # Farsi yeh ی
    0x06D2: (0xFBAE, 0xFBAF, 0, 0),             # yeh barree
    0x06D3: (0xFBB0, 0xFBB1, 0, 0),             # yeh barree with hamza
}

#: Mandatory lam-alef ligatures: ``alef code point -> (isolated, final)``.
#: Persian typography requires these; without them ``لا`` renders as two disconnected
#: glyphs, which readers immediately notice as wrong.
_LAM_ALEF = {
    0x0622: (0xFEF5, 0xFEF6),   # lam + alef madda
    0x0623: (0xFEF7, 0xFEF8),   # lam + alef hamza above
    0x0625: (0xFEF9, 0xFEFA),   # lam + alef hamza below
    0x0627: (0xFEFB, 0xFEFC),   # lam + alef
}

_LAM = 0x0644

#: Arabic-script code point ranges, used for direction and encoding heuristics.
_ARABIC_RANGES = (
    (0x0600, 0x06FF),   # Arabic
    (0x0750, 0x077F),   # Arabic Supplement
    (0x08A0, 0x08FF),   # Arabic Extended-A
    (0xFB50, 0xFDFF),   # Arabic Presentation Forms-A
    (0xFE70, 0xFEFF),   # Arabic Presentation Forms-B
)

#: Hebrew ranges, which are also right-to-left.
_HEBREW_RANGES = ((0x0590, 0x05FF), (0xFB1D, 0xFB4F))

#: The Persian letters a user can legitimately expect to see rendered correctly.
PERSIAN_SPECIFIC = "پچژگکی"


def _in_ranges(code_point: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(low <= code_point <= high for low, high in ranges)


def _is_arabic(code_point: int) -> bool:
    """Whether *code_point* belongs to the Arabic script."""
    return _in_ranges(code_point, _ARABIC_RANGES)


def contains_arabic(text: str) -> bool:
    """Whether *text* contains at least one Arabic-script character."""
    return any(_is_arabic(ord(ch)) for ch in text)


def is_rtl_text(text: str) -> bool:
    """Guess the base direction of *text*.

    Uses the "first strong character" rule from UAX #9: the first character with an
    unambiguous direction decides.  Digits, punctuation and whitespace are neutral and are
    skipped, which is what makes ``"123 سلام"`` correctly RTL while ``"123 hello"`` is LTR.
    """
    for ch in text:
        if _in_ranges(ord(ch), _ARABIC_RANGES) or _in_ranges(ord(ch), _HEBREW_RANGES):
            return True
        category = unicodedata.bidirectional(ch)
        if category in ("L", "R", "AL"):
            return category in ("R", "AL")
    return False


def strip_diacritics(text: str) -> str:
    """Remove Arabic combining marks.

    Useful when a source uses harakat that render poorly at small subtitle sizes.
    """
    return "".join(ch for ch in text if ch not in _TRANSPARENT)


def to_persian_characters(text: str) -> str:
    """Normalise Arabic look-alikes to their Persian forms.

    ``ي`` (U+064A) becomes ``ی`` (U+06CC) and ``ك`` (U+0643) becomes ``ک`` (U+06A9).
    Persian readers perceive the Arabic variants as misspellings, and — more practically —
    a font chosen for Persian may not contain the Arabic glyphs.
    """
    return text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")


# ======================================================================================
# Shaping
# ======================================================================================
def _joins_forward(code_point: int) -> bool:
    """Whether the letter can connect to the character that follows it (to its left)."""
    return chr(code_point) in _DUAL_JOINING


def _joins_backward(code_point: int) -> bool:
    """Whether the letter can connect to the character that precedes it (to its right)."""
    char = chr(code_point)
    return char in _DUAL_JOINING or char in _RIGHT_JOINING


def _neighbour_index(chars: list[str], start: int, step: int) -> int | None:
    """Find the next non-transparent character index, skipping diacritics.

    Diacritics must not break a joining context: ``بَ`` followed by ``ا`` still connects.
    """
    index = start
    while 0 <= index < len(chars):
        if chars[index] not in _TRANSPARENT:
            return index
        index += step
    return None


def shape_arabic(text: str) -> str:
    """Replace Arabic letters with their correct contextual presentation forms.

    Applies, in order:

    * the mandatory ``lam-alef`` ligature,
    * context-sensitive isolated/initial/medial/final selection,
    * passthrough for diacritics, punctuation, digits and non-Arabic text.

    The result is a string that renders correctly on any engine, including those without
    HarfBuzz.  It is **not** idempotent in the sense of being safe to apply twice — running
    it on already-shaped text would look for presentation forms (which are not in the
    joining tables) and leave them untouched, so the practical risk is low, but the
    subtitle manager tracks whether a file has already been processed.

    Examples
    --------
    >>> shape_arabic("سلام")
    '\\ufeb3\\ufefc\\ufee1'
    >>> shape_arabic("گل")
    '\\ufb94\\ufede'

    Note how ``سلام`` collapses from four code points to three: the ``lam`` and the ``alef``
    are replaced by the mandatory lam-alef ligature, which is what makes the word read as a
    single connected unit.
    """
    if not text:
        return text

    chars = list(text)
    output: list[str] = []
    index = 0

    while index < len(chars):
        current = chars[index]
        code_point = ord(current)

        # -- Mandatory lam-alef ligature ---------------------------------------------
        if code_point == _LAM:
            next_index = _neighbour_index(chars, index + 1, 1)
            if next_index is not None and ord(chars[next_index]) in _LAM_ALEF:
                isolated, final = _LAM_ALEF[ord(chars[next_index])]
                prev_index = _neighbour_index(chars, index - 1, -1)
                connects_back = (
                    prev_index is not None
                    and _joins_forward(ord(chars[prev_index]))
                    and _joins_backward(_LAM)
                )
                output.append(chr(final if connects_back else isolated))
                # Preserve any diacritics that sat between the lam and the alef.
                output.extend(chars[index + 1 : next_index])
                index = next_index + 1
                continue

        # -- Ordinary letter -----------------------------------------------------------
        forms = _ARABIC_FORMS.get(code_point)
        if forms is None:
            output.append(current)
            index += 1
            continue

        isolated, final, initial, medial = forms

        prev_index = _neighbour_index(chars, index - 1, -1)
        next_index = _neighbour_index(chars, index + 1, 1)

        connects_back = (
            prev_index is not None
            and _joins_forward(ord(chars[prev_index]))
            and _joins_backward(code_point)
        )
        connects_forward = (
            next_index is not None
            and _joins_forward(code_point)
            and _joins_backward(ord(chars[next_index]))
        )

        if connects_back and connects_forward and medial:
            output.append(chr(medial))
        elif connects_back and final:
            output.append(chr(final))
        elif connects_forward and initial:
            output.append(chr(initial))
        else:
            output.append(chr(isolated))

        index += 1

    return "".join(output)


# ======================================================================================
# Bidirectional reordering
# ======================================================================================
@dataclass(slots=True)
class _Run:
    """A maximal span of characters sharing one resolved direction."""

    text: str
    rtl: bool
    neutral: bool = False


def _char_direction(char: str) -> str | None:
    """Classify one character as ``"R"``, ``"L"`` or ``None`` when neutral.

    Digits are reported as ``"L"`` rather than neutral, which is essential: a number inside
    a Persian sentence (``درس 12 صفحه``) is written left-to-right and must never be
    reversed.  Treating digits as neutral makes them part of the surrounding RTL run, and
    the whole string then reverses — turning ``12`` into ``21``, one of the most common
    bugs in hand-rolled RTL rendering.
    """
    code_point = ord(char)
    if _in_ranges(code_point, _ARABIC_RANGES) or _in_ranges(code_point, _HEBREW_RANGES):
        return "R"
    category = unicodedata.bidirectional(char)
    if category in ("R", "AL"):
        return "R"
    if category in ("L", "EN", "AN"):
        # Latin letters, European digits and Arabic-Indic digits all run left-to-right.
        return "L"
    return None


def _split_runs(text: str, base_rtl: bool) -> list[_Run]:
    """Split *text* into directional runs.

    Whitespace becomes its own neutral run rather than being absorbed into the preceding
    one.  That is what keeps ``درس 12 صفحه`` correctly spaced: with the space glued to
    ``درس``, reversing the run order would move the word separator to the wrong side and
    produce doubled spaces.

    Punctuation, by contrast, attaches to the run it follows, because a full stop or a
    comma belongs with the word it terminates.
    """
    runs: list[_Run] = []
    buffer: list[str] = []
    buffer_rtl = base_rtl

    def flush() -> None:
        if buffer:
            runs.append(_Run("".join(buffer), buffer_rtl))
            buffer.clear()

    for char in text:
        if char.isspace():
            flush()
            # Merge consecutive whitespace into a single separator run.
            if runs and runs[-1].neutral:
                runs[-1].text += char
            else:
                runs.append(_Run(char, base_rtl, neutral=True))
            continue

        direction = _char_direction(char)
        if direction is None:
            # Punctuation and symbols inherit the direction of the run they follow.
            buffer.append(char)
            continue

        is_rtl = direction == "R"
        if buffer and is_rtl != buffer_rtl:
            flush()
        buffer_rtl = is_rtl
        buffer.append(char)

    flush()
    return runs


def reorder_bidi(text: str, *, base_rtl: bool | None = None) -> str:
    """Reorder *text* into visual (left-to-right) order.

    Implements the practical subset of UAX #9 that subtitles require: directional run
    splitting with the first-strong-character rule for the base direction, then reversal of
    the run sequence and of each right-to-left run.

    Latin words, numbers and file paths embedded in Persian text keep their internal order,
    which is the behaviour viewers expect.

    Examples
    --------
    >>> reorder_bidi("سلام ABC")
    'ABC مالس'
    >>> reorder_bidi("hello")
    'hello'
    """
    if not text:
        return text

    rtl_base = is_rtl_text(text) if base_rtl is None else base_rtl
    if not rtl_base:
        return text

    runs = _split_runs(text, rtl_base)

    visual: list[str] = []
    for run in reversed(runs):
        if run.neutral or not run.rtl:
            # Separators and left-to-right runs keep their internal order; only their
            # position in the sequence changes.
            visual.append(run.text)
        else:
            visual.append(run.text[::-1])
    return "".join(visual)


def prepare_for_renderer(
    text: str,
    *,
    shape: bool = False,
    reorder: bool = False,
    to_persian: bool = False,
    base_rtl: bool | None = None,
) -> str:
    """Apply the requested normalisation steps to one subtitle string.

    The defaults (``shape=False``, ``reorder=False``) are deliberately conservative: modern
    libVLC shapes and reorders on its own, and doing it twice produces broken text.  The
    flags are switched on only for renderers known to lack that support, or when producing
    ASS files.
    """
    result = text
    if to_persian and contains_arabic(result):
        result = to_persian_characters(result)
    if shape and contains_arabic(result):
        result = shape_arabic(result)
    if reorder:
        result = reorder_bidi(result, base_rtl=base_rtl)
    return result


# ======================================================================================
# Encoding detection
# ======================================================================================
@dataclass(frozen=True, slots=True)
class EncodingDetection:
    """Outcome of :func:`detect_encoding`."""

    encoding: str
    confidence: float
    has_bom: bool = False
    sample: str = ""

    @property
    def is_utf8(self) -> bool:
        """Whether the file is already in the encoding libVLC expects."""
        return self.encoding.lower().replace("-", "") in ("utf8", "utf8sig")

    def __str__(self) -> str:
        return f"{self.encoding} (confidence {self.confidence:.0%})"


#: Byte-order marks, checked before anything else because they are definitive.
_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32-le"),
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)

#: Legacy encodings worth trying, with the language they typically carry.  Windows-1256 is
#: listed first because it is by far the most common encoding for Persian subtitle files in
#: the wild.
_LEGACY_ENCODINGS: tuple[tuple[str, str], ...] = (
    ("cp1256", "arabic"),
    ("iso-8859-6", "arabic"),
    ("cp1252", "western"),
    ("cp1251", "cyrillic"),
)


def _arabic_score(text: str) -> float:
    """Fraction of non-space characters that are Arabic script.

    A wrong encoding typically decodes Arabic bytes into Latin-1 punctuation soup, so a high
    score is strong evidence that the encoding guess was right.
    """
    meaningful = [ch for ch in text if not ch.isspace()]
    if not meaningful:
        return 0.0
    arabic = sum(1 for ch in meaningful if _is_arabic(ord(ch)))
    return arabic / len(meaningful)


def _replacement_score(text: str) -> float:
    """Fraction of characters that failed to decode, or decoded to control characters."""
    if not text:
        return 1.0
    bad = sum(
        1
        for ch in text
        if ch == "\ufffd" or (unicodedata.category(ch) == "Cc" and ch not in "\r\n\t")
    )
    return bad / len(text)


def detect_encoding(data: bytes, *, sample_size: int = 262_144) -> EncodingDetection:
    """Identify the character encoding of raw subtitle *data*.

    Strategy, in order of decreasing certainty:

    1. **Byte-order mark** — definitive when present.
    2. **Strict UTF-8** — if the bytes decode as UTF-8, they are UTF-8.  Pure ASCII passes
       this test and is correctly reported as UTF-8, since ASCII is a subset of it.
    3. **Legacy single-byte encodings** — each candidate is decoded and scored on how much
       plausible Arabic it yields and how few replacement characters appear.

    Parameters
    ----------
    data:
        Raw file bytes.
    sample_size:
        Number of bytes to examine.  Subtitle files are small, but sampling keeps the
        function cheap if it is ever pointed at something large.

    Returns
    -------
    EncodingDetection
        The best guess, with a confidence value and a decoded sample so callers can log
        what the text actually looks like.
    """
    if not data:
        return EncodingDetection("utf-8", 1.0)

    sample = data[:sample_size]

    # -- 1. Byte-order mark ------------------------------------------------------------
    for bom, encoding in _BOMS:
        if sample.startswith(bom):
            decoded = _safe_decode(sample, encoding)
            return EncodingDetection(encoding, 1.0, has_bom=True, sample=decoded[:200])

    # -- 2. Strict UTF-8 ---------------------------------------------------------------
    try:
        decoded = sample.decode("utf-8")
        # Valid UTF-8 with actual multi-byte content is conclusive.
        confidence = 1.0 if any(byte > 0x7F for byte in sample) else 0.95
        return EncodingDetection("utf-8", confidence, sample=decoded[:200])
    except UnicodeDecodeError:
        pass

    # -- 3. Legacy encodings -----------------------------------------------------------
    best = EncodingDetection("cp1256", 0.0, sample="")
    for encoding, family in _LEGACY_ENCODINGS:
        decoded = _safe_decode(sample, encoding)
        if not decoded:
            continue

        bad = _replacement_score(decoded)
        if bad > 0.02:
            # Too many undecodable bytes: this encoding is simply wrong.
            continue

        arabic = _arabic_score(decoded)
        # Arabic-capable encodings are scored primarily on how much Arabic they produce;
        # a Western encoding can only win when there is no Arabic to be found at all.
        if family == "arabic":
            confidence = 0.55 + 0.45 * min(1.0, arabic * 2.0)
        else:
            confidence = 0.35 * (1.0 - arabic) * (1.0 - bad)

        if confidence > best.confidence:
            best = EncodingDetection(encoding, confidence, sample=decoded[:200])

    if best.confidence <= 0.0:
        # Nothing looked plausible.  Windows-1256 decodes any byte sequence, so it is the
        # safest lossy fallback for the Arabic material this application targets.
        decoded = _safe_decode(sample, "cp1256")
        return EncodingDetection("cp1256", 0.1, sample=decoded[:200])

    return best


def _safe_decode(data: bytes, encoding: str) -> str:
    """Decode with a replacement policy, never raising."""
    try:
        return data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        try:
            return data.decode(encoding, errors="replace")
        except LookupError:
            return ""


def transcode_to_utf8(
    source: str | Path | bytes,
    *,
    encoding: str | None = None,
    strip_bom: bool = True,
) -> tuple[str, EncodingDetection]:
    """Decode *source* and return UTF-8 text ready for libVLC.

    Parameters
    ----------
    source:
        Raw bytes, or a path to a subtitle file.  ``bytes`` is always treated as content and
        ``str``/``Path`` always as a path, so the two can never be confused.
    encoding:
        Force a specific encoding instead of auto-detecting.
    strip_bom:
        Remove a leading BOM.  libVLC renders a stray BOM as a visible glyph on the first
        line, which is a common and ugly artefact.

    Returns
    -------
    tuple[str, EncodingDetection]
        The decoded text and the detection result, so callers can log or report what was
        assumed.
    """
    if isinstance(source, bytes):
        data = source
    else:
        data = Path(source).read_bytes()

    detection = (
        EncodingDetection(encoding, 1.0)
        if encoding
        else detect_encoding(data)
    )

    try:
        text = data.decode(detection.encoding)
    except (UnicodeDecodeError, LookupError):
        text = _safe_decode(data, detection.encoding)

    if strip_bom:
        text = text.lstrip("\ufeff")

    # Normalise line endings so the parsers only ever deal with "\n".
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, detection
