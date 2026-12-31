"""
Transcriber Module

This module handles speech-to-text transcription using multiple APIs.
It provides a clean interface for transcribing audio files using
Groq (Whisper Large V3 / Large V3 Turbo), Soniox (async upload, Live streaming)
and ElevenLabs (Scribe v3, file upload).

Classes:
    AbstractTranscriber: Base class for all transcriber implementations
    GroqTranscriber: Handles transcription using Groq API
    SonioxAsyncTranscriber: Handles transcription using the Soniox async REST API
    SonioxLiveTranscriber: Handles live transcription using the Soniox WebSocket RT API
    ElevenLabsTranscriber: Handles transcription using the ElevenLabs Scribe file API
"""

import os
import re
import time
import logging
import threading
import socket
from abc import ABC, abstractmethod
from typing import Optional

from groq import Groq, AuthenticationError

from config import (
    GROQ_MODEL, GROQ_LARGE_MODEL, GROQ_TIMEOUT_SECONDS, TEXT_ARCHIVE_FOLDER,
    GROQ_API_KEY, SONIOX_API_KEY, API_DISPLAY, ENGINE_TOKENS, CONNECT_TIMEOUT_SECONDS,
    DICTATION_LANGUAGES,
    SONIOX_ASYNC_API_BASE, SONIOX_ASYNC_MODEL, SONIOX_ASYNC_POLL_INTERVAL,
    SONIOX_ASYNC_MAX_POLL_ATTEMPTS, SONIOX_ASYNC_DELETE_TIMEOUT_SECONDS,
    SONIOX_WS_URL, SONIOX_RT_MODEL, SONIOX_LIVE_FINALIZE_DELAY,
    SONIOX_LIVE_FINALIZE_TIMEOUT, SONIOX_LIVE_POLL_SECONDS, SONIOX_LIVE_CLOSE_TIMEOUT,
    SONIOX_CONTEXT, soniox_live_endpointing_params,
    ELEVENLABS_API_KEY, ELEVENLABS_API_BASE, ELEVENLABS_MODEL, ELEVENLABS_NO_VERBATIM,
    ELEVENLABS_TIMEOUT_SECONDS, ELEVENLABS_KEYTERMS,
    ELEVENLABS_DELETE_DELAY_SECONDS, ELEVENLABS_DELETE_TIMEOUT_SECONDS,
    RATE, CHANNELS, FILE_ONLY,
)

logger = logging.getLogger('Thoughtborne.Transcriber')


class MissingAPIKeyError(ValueError):
    """Raised at transcriber construction when the required API key is not set in
    the install directory's `.env` (#40). Subclasses ValueError so existing handlers
    keep working; carries the key's name so callers (carousel skip, startup
    fallback) can say precisely which key is missing."""

    def __init__(self, env_var: str, transcriber_label: str):
        self.env_var = env_var
        super().__init__(f"{env_var} is required for {transcriber_label}")


class _ErrorTag:
    """Mutable one-shot holder so an engine's transcribe can report that the call
    failed with a transport/API error rather than completing clean-but-empty
    (#141), without changing the ABC's `transcribe() -> str` contract. Every
    engine sets it on its error paths since #138, so a clean-but-empty result is
    told apart from an outage on every slot -- what generalizes the honest
    no-speech verdict beyond Soniox Live.

    The caller allocates one per call and reads .errored / .reason afterwards, so
    it is inherently thread-safe across the parallel transcriptions -- unlike a
    mutable attribute on the shared transcriber singleton.

    reason is a coarse category for #159's panel, meaningful only when errored:
    "auth" | "no-connection" | "rate-limited" | "service-error" | "no-credit"
    (#179; unknown errors default to "service-error"); None on a clean run."""
    __slots__ = ("errored", "reason")

    def __init__(self):
        self.errored = False
        self.reason = None


def _one_line_error(error: BaseException) -> str:
    """Collapse an exception to one console-safe line (#124).

    Some exceptions render str() as a multi-line block -- e.g. an httpx error
    whose str() spans several lines. Interpolated straight into a console log
    message, that reintroduces the multi-line console flood #117 removed for
    tracebacks, pushing the FAILED panel off screen. Callers keep exc_info=True,
    so thoughtborne.log still records the full exception; this is only what the
    receding console one-liner shows.

    Collapses to the exception class name plus the first non-empty line of str().
    """
    text = str(error).strip()
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return f"{type(error).__name__}: {first}" if first else type(error).__name__


def _http_timeout(seconds: float):
    """The timeout of one HTTP request: `seconds` for each wait on the service, and
    the shared CONNECT_TIMEOUT_SECONDS for connecting (#352). A bare number handed to
    httpx would count for connecting too."""
    import httpx
    return httpx.Timeout(seconds, connect=CONNECT_TIMEOUT_SECONDS)


# ---- coarse error categories for the per-call sink (#138) ------------------
# Each maps a provider-specific failure onto one of the _ErrorTag reasons
# (auth / no-connection / rate-limited / service-error / no-credit). Unknown ->
# service-error. no-credit is an HTTP 402 -- an unfunded account (#179).

# Class names, not isinstance, so httpx is not force-imported here and a
# partially-stubbed httpx (as in the tests) is never attribute-probed. A builtin
# ConnectionError/TimeoutError from a raw socket layer maps too.
_CONNECTION_ERROR_NAMES = frozenset({
    "ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout",
    "PoolTimeout", "TimeoutException", "RemoteProtocolError",
    "ConnectionError", "TimeoutError",
})


def _groq_error_reason(e) -> str:
    """Groq SDK exception -> coarse reason (#138). The import is lazy so the
    module never depends on these symbols at import time."""
    from groq import (AuthenticationError, APIConnectionError, APITimeoutError,
                      RateLimitError, APIStatusError)
    if isinstance(e, AuthenticationError):
        return "auth"
    if isinstance(e, (APIConnectionError, APITimeoutError)):
        return "no-connection"
    if isinstance(e, RateLimitError):
        return "rate-limited"
    if isinstance(e, APIStatusError):
        sc = getattr(e, "status_code", None)
        if sc == 401:
            return "auth"
        if sc == 402:
            return "no-credit"     # unfunded account (#179)
        if sc == 429:
            return "rate-limited"
        return "service-error"     # 5xx and other 4xx
    return "service-error"


def _http_status_reason(status_code) -> str:
    """Soniox async httpx status code -> coarse reason (#138)."""
    if status_code == 401:
        return "auth"
    if status_code == 402:
        return "no-credit"         # unfunded account (#179)
    if status_code == 429:
        return "rate-limited"
    return "service-error"         # 5xx / other 4xx


def _httpx_exc_reason(e) -> str:
    """A generic exception raised in the Soniox async REST path -> coarse reason
    (#138). A connect/timeout error (httpx's or the builtin) is no-connection;
    everything else is service-error."""
    return "no-connection" if type(e).__name__ in _CONNECTION_ERROR_NAMES else "service-error"


def _elevenlabs_error_detail(response) -> dict:
    """The `detail` object of an ElevenLabs error body, or {} when the body is not
    JSON or `detail` is not an object (#343). Measured bodies always carry the
    object form {type, code, message, status, request_id}; nothing else is parsed."""
    try:
        detail = response.json().get("detail")
    except Exception:
        return {}
    return detail if isinstance(detail, dict) else {}


def _elevenlabs_error_reason(status_code, detail) -> str:
    """ElevenLabs HTTP error -> coarse reason (#343). The status alone misleads both
    ways (measured 2026-11-17): a wrong key comes back as 400 or 401, and the free
    plan's used-up quota as 401. So the body is read before the status, and the
    status map is only the fallback. It also covers 402, which the docs name but
    nobody saw, and 429, seen once (2026-11-18) with `system_busy` in the body: the
    service's own overload, not a limit of the caller. Both readings share the
    rate-limited reason, whose panel row names both."""
    if detail.get("code") == "quota_exceeded":
        return "no-credit"
    if detail.get("type") == "authentication_error":
        return "auth"
    return _http_status_reason(status_code)


class AbstractTranscriber(ABC):
    """Abstract base class for all transcriber implementations"""
    
    def __init__(self):
        """Initialize the transcriber"""
        self._ensure_directories()
    
    def _ensure_directories(self):
        """Create text archive directory if it doesn't exist"""
        TEXT_ARCHIVE_FOLDER.mkdir(parents=True, exist_ok=True)
        logger.info(f"Text archive folder ready: {TEXT_ARCHIVE_FOLDER}", extra=FILE_ONLY)

    def _report_auth_failure(self, env_var: str, detail: str = "") -> None:
        """Emit one uniform, actionable console line for a rejected API key.

        The full stack trace is logged separately by the caller; this is the
        short, human-facing line. It goes through logger.error so it rides the
        same non-blocking console path as the rest of the module (no raw print
        from worker or session threads).
        """
        suffix = f" ({detail})" if detail else ""
        logger.error(
            f"[AUTH] {self.get_name()}: API key rejected{suffix}. "
            f"Check {env_var} in .env, then restart Thoughtborne."
        )

    @property
    def is_live(self) -> bool:
        """Whether this transcriber supports live audio streaming.

        Returns True if the transcriber needs audio chunks sent during recording
        rather than receiving a complete file after recording.
        """
        return False

    @abstractmethod
    def transcribe(self, audio_file_path: str, duration_seconds: float) -> str:
        """
        Transcribe an audio file
        
        Args:
            audio_file_path: Path to the audio file
            duration_seconds: Duration of the audio in seconds
            
        Returns:
            Transcribed text
        """
        pass
    
    @abstractmethod
    def test_transcription(self, test_file_path: str) -> Optional[str]:
        """
        Test transcription with a specific file
        
        Args:
            test_file_path: Path to test audio file
            
        Returns:
            Transcribed text or None if failed
        """
        pass
    
    @abstractmethod
    def get_name(self) -> str:
        """Get the name of this transcriber"""
        pass
    
    def save_transcript(self, text: str, timestamp: str, engine: Optional[str] = None) -> Optional[str]:
        """
        Save transcript to text archive

        Args:
            text: Transcribed text to save
            timestamp: Timestamp for filename
            engine: Producing-engine token (#62), appended as
                text_<ts>_<engine>.txt so the archive shows which engine made
                the text. None or empty keeps the legacy text_<ts>.txt name --
                a byte-identical, defensive default.

        Returns:
            Path to saved file or None if failed
        """
        if not text:
            return None

        try:
            stem = f"text_{timestamp}_{engine}" if engine else f"text_{timestamp}"
            filename = TEXT_ARCHIVE_FOLDER / f"{stem}.txt"
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(text)
            
            logger.info(f"Text archived: {filename} ({len(text)} chars)", extra=FILE_ONLY)
            return str(filename)
            
        except Exception as e:
            logger.error(f"Failed to save transcript: {e}")
            return None

    # Marks that end a sentence, so a capitalized filler right after one is
    # genuinely sentence-initial. ":" is included on purpose: the model
    # capitalizes a filler after a colon when it treats what follows as a new
    # sentence, and keeping that move leaves Live output unchanged (#97
    # measurement: 2 such cases, all currently capitalized). Widening this set
    # can never add a wrong capital -- the move is already gated on the filler
    # itself being uppercase (a strict subset of the pre-#97 always-move).
    _SENTENCE_END = frozenset(".!?…:")
    # Closing quotes/brackets skipped through on the backward look: they can sit
    # between a sentence-ender and the next sentence's first token
    # (SATZ." Ähm ...), so they must not hide the sentence start. Live emits the
    # straight " ; the rest are defensive and semantically transparent.
    _CAP_TRANSPARENT = frozenset('"' + "'" + '”’»)]}')

    def _at_sentence_start(self, text: str, idx: int) -> bool:
        """True if position idx begins a new sentence: scanning left past
        whitespace and transparent closing quotes/brackets reaches a
        sentence-ending mark (. ! ? …), a colon, or the start of the text."""
        j = idx - 1
        while j >= 0 and (text[j].isspace() or text[j] in self._CAP_TRANSPARENT):
            j -= 1
        return j < 0 or text[j] in self._SENTENCE_END

    def _quoted_spans(self, text: str) -> list[tuple[int, int]]:
        """Index pairs (open, close) of straight-double-quote spans, matched
        positionally (1st-2nd, 3rd-4th, ...). A lone unpaired quote is dropped:
        it protects nothing (#101), so a stray '"' can never switch the filler
        filter off for everything that follows it."""
        quotes = [i for i, ch in enumerate(text) if ch == '"']
        return [(quotes[i], quotes[i + 1]) for i in range(0, len(quotes) - 1, 2)]

    def _remove_spoken_fillers(self, transcript: str) -> str:
        """Remove spoken hesitation fillers ("ähm"/"äh") that some engines
        transcribe verbatim (#31; generalized to every engine in #97).

        Additions-only counterpart to the Groq end-artifact filters (which
        stay untouched). Origin: the #31 quality gate
        (a maintainer-local 13-sample comparison, 2026-06; summary in the #31
        CHANGELOG entry) found 172 inline fillers on the Soniox V4 async path,
        exclusively the forms "ähm"/"äh".
        A larger Soniox Live sample (#97) confirmed the same two forms and
        nothing else, delimited almost always by a following comma, rarely a
        period (the older V4 corpus also showed the three-dot ellipsis).
        Removal drops the filler plus its immediately following delimiter and
        spacing, re-capitalizes the next word when a sentence-initial
        capitalized filler preceded a lowercase one, and trims a comma left
        dangling at the very end. Where that delimiter was the sentence's own
        terminal mark and the text really continues with a new sentence (or
        ends), the mark is put back in place of the comma that preceded the
        filler, so 'Das ist gut, ähm. Und dann kam er.' keeps its two
        sentences instead of welding them into one (#242). The capital is
        moved only at a genuine sentence start (see _at_sentence_start), so a
        filler capitalized mid-clause can never push a wrong capital onto the
        following word.
        Fillers the user deliberately quotes are exempt: a filler whose match
        falls inside a balanced pair of straight double quotes ("...") is left
        verbatim (#101), so 'Er sagte "ähm".' keeps its quoted word instead of
        collapsing to '""'. Quote pairs are taken positionally (1st-2nd,
        3rd-4th, ...); a lone unpaired quote protects nothing, so a stray quote
        character cannot silently switch the filter off for the rest of the
        transcript.
        Deliberately not filtered: any other form -- "eh"/"hm"/"naja" are real
        words or meaning-bearing particles, not hesitation noise.
        """
        if not transcript:
            return transcript

        original = transcript
        # Word-boundary matching is load-bearing: umlauts are \w in Python's
        # unicode re, so "ähm" inside "Lähmung" or "äh" inside "ähnlich"
        # cannot match.
        filler_re = re.compile(r"\b(?:ähm|äh)\b", re.IGNORECASE)
        # Delimiter the model attaches to the filler itself (corpus-exact:
        # comma, three-dot ellipsis, or period) plus the gluing whitespace.
        # "!" and "?" are consumed as well (#242): they are not corpus forms of
        # their own but sentence enders the re-emit below puts back -- left
        # unconsumed they stayed behind orphaned ("Das ist gut, ! Und dann.").
        # A comma may precede the mark: Soniox Live sometimes writes "Ähm,.",
        # and taking only the comma left a stray ". ." (#342).
        trail_re = re.compile(r",?(?:\.{3}|[.!?])?[ \t]*")
        quoted_spans = self._quoted_spans(transcript)

        out = []
        pos = 0
        removed = 0
        ends_at_eos = False
        cap_pending = False
        for m in filler_re.finditer(transcript):
            if m.start() < pos:
                continue
            if any(a < m.start() < b for a, b in quoted_spans):
                # Filler inside a deliberate quote -- leave it verbatim (#101).
                continue
            if transcript[pos:m.start()]:
                # Real text in between -- a pending capitalization from an
                # earlier filler chain cannot reach across it.
                cap_pending = False
            end = trail_re.match(transcript, m.end()).end()
            out.append(transcript[pos:m.start()])
            removed += 1
            logger.debug(f"Removed spoken filler: '{transcript[m.start():end]}' at {m.start()}")
            trail = transcript[m.end():end].lstrip(",")
            ender = ("..." if trail.startswith("...")
                     else trail[:1] if trail[:1] in (".", "!", "?") else "")
            if ender:
                kept = "".join(out).rstrip(" \t")
                if kept[-1:] in (",", ";"):
                    # That mark delimited the filler, not the sentence -- keeping
                    # it would put the re-emitted ender behind it ("gut,.").
                    kept = kept[:-1].rstrip(" \t")
                after = transcript[end:].lstrip()
                # An uppercase next word, or nothing at all, is what makes this a
                # sentence boundary; a lowercase one means the mark was mid-clause
                # noise, and then the pre-#242 path runs unchanged. A digit stays
                # with that old path on purpose: "3 Punkte folgen" is not
                # distinguishable from a mid-sentence "3 Euro".
                boundary = not after or after[0].isupper()
                # Never re-emit behind a mark that already ends the sentence
                # ("?.", ":."). Asking the helper about the end of the kept text
                # finds that mark through the closing quotes/brackets that may
                # follow it ('SATZ."'). And never against whitespace, where the
                # ender would dangle in front of a line break instead of closing
                # a word.
                attachable = (bool(kept) and not kept[-1].isspace()
                              and not self._at_sentence_start(kept, len(kept)))
                if boundary and attachable:
                    out = [kept, ender]
                    if end < len(transcript) and not transcript[end].isspace():
                        out.append(" ")
            cap_pending = cap_pending or (
                m.group(0)[0].isupper()
                and self._at_sentence_start(transcript, m.start())
            )
            if (cap_pending and end < len(transcript) and transcript[end].islower()
                    and not filler_re.match(transcript, end)):
                # The sentence-initial filler (or filler chain, "Äh, ähm, ...")
                # carried the capitalization -- move it to the word that now
                # starts the sentence. When another filler follows directly,
                # defer the move until the chain ends, so the flip never eats
                # the next filler's first letter.
                out.append(transcript[end].upper())
                end += 1
                cap_pending = False
            pos = end
            ends_at_eos = pos >= len(transcript)
        if not removed:
            return transcript

        out.append(transcript[pos:])
        text = "".join(out)
        if ends_at_eos:
            # A filler removed at the very end can leave ", " dangling.
            text = text.rstrip()
            if text.endswith(","):
                text = text[:-1].rstrip()

        logger.debug(f"Removed {removed} spoken filler(s): {len(original)} -> {len(text)} chars")
        return text


class GroqTranscriber(AbstractTranscriber):
    """Handles transcription using Groq Whisper API.

    Serves both Whisper variants ('groq' = Large V3 Turbo, 'groq-large' =
    full Large V3, #36): same endpoint, same auth, same hallucination
    artifact class — so one class parameterized by model instead of a subclass.
    """

    def __init__(self, model: str = GROQ_MODEL, display_name: str = API_DISPLAY["groq"]["label"]):
        """Initialize the transcriber with API key"""
        super().__init__()
        self.model = model
        self.display_name = display_name
        self.api_key = self._get_api_key()
        self.client = None
        self._initialize_client()
    
    def _get_api_key(self) -> str:
        """Get the Groq API key, as config read it from the install directory's .env."""
        if not GROQ_API_KEY:
            logger.debug("GROQ_API_KEY not set in .env")
            raise MissingAPIKeyError("GROQ_API_KEY", "Groq transcriber")

        logger.info("Using the Groq API key from .env", extra=FILE_ONLY)
        return GROQ_API_KEY
    
    def _initialize_client(self):
        """Initialize Groq client"""
        try:
            self.client = Groq(api_key=self.api_key,
                               timeout=_http_timeout(GROQ_TIMEOUT_SECONDS))
            logger.info("Groq client initialized successfully", extra=FILE_ONLY)
        except Exception as e:
            logger.error(f"Failed to initialize Groq client: {e}")
            raise
    
    def get_name(self) -> str:
        """Get the name of this transcriber"""
        return self.display_name
    
    def _clean_groq_hallucinations(self, transcript: str) -> str:
        """
        Remove common hallucination patterns from Groq transcriptions

        Groq (Whisper v3 Turbo) often adds "Vielen Dank" or similar phrases
        at the end of German transcriptions without context.
        Also removes incomplete word fragments similar to Soniox.
        """
        if not transcript:
            return transcript

        original = transcript

        # Phrase hallucinations (longer patterns, checked with rstrip)
        phrase_patterns = [
            "Vielen Dank für Ihre Aufmerksamkeit.",
            "Vielen Dank für Ihre Aufmerksamkeit",
            "Vielen Dank.",
            "Vielen Dank",
            "Danke.",
            "Danke",
            "Ich danke Ihnen.",
            "Ich danke Ihnen",
        ]

        def phrase_pass(text: str) -> Optional[str]:
            """One sweep over the phrase list; the cleaned text, or None when no
            phrase applies. A helper so the sweep can run a second time after a
            fragment strip (#242) -- the fragment hides the phrase from the
            first sweep, and before this the list was never consulted again."""
            for pattern in phrase_patterns:
                if text.rstrip().endswith(pattern):
                    cleaned = text.rstrip()[:-len(pattern)].rstrip()
                    if cleaned and len(cleaned) > 10:
                        logger.debug(f"Removed Groq hallucination: '{pattern}' at end")
                        logger.debug(f"Original ending: ...'{original[-50:] if len(original) > 50 else original}'")
                        logger.debug(f"Cleaned to: ...'{cleaned[-50:] if len(cleaned) > 50 else cleaned}'")
                        return cleaned
            return None

        # Check phrase patterns
        phrase_cleaned = phrase_pass(transcript)
        if phrase_cleaned is not None:
            return phrase_cleaned

        # Word fragment hallucinations (with leading space)
        fragment_patterns = [
            " und",
            " Und",
            " Das",
            " In",
            " Also",
            " Für",
            " Oder",
        ]

        for pattern in fragment_patterns:
            if transcript.endswith(pattern):
                transcript = transcript[:-len(pattern)]
                logger.debug(f"Removed Groq hallucination: '{pattern}' at end")
                break

        if transcript != original:
            # A fragment was stripped -- consult the phrase list once more, since
            # the fragment is exactly what defeated the match above. Once, not to
            # a fixed point: one fragment can uncover at most one phrase.
            phrase_cleaned = phrase_pass(transcript)
            if phrase_cleaned is not None:
                return phrase_cleaned
            logger.debug(f"Original ending: ...'{original[-30:]}'")
            logger.debug(f"Cleaned to: ...'{transcript[-30:]}'")

        return transcript
    
    def transcribe(self, audio_file_path: str, duration_seconds: float, *,
                   error_sink: Optional['_ErrorTag'] = None) -> str:
        """
        Transcribe an audio file using Groq Whisper API

        Args:
            audio_file_path: Path to the audio file
            duration_seconds: Duration of the audio in seconds
            error_sink: Optional _ErrorTag the caller reads afterwards to learn
                that this call failed with a transport/API error instead of
                completing clean-but-empty (#138). Set on every error path with a
                coarse reason; never set on a completed run, however empty.

        Returns:
            Transcribed text
        """
        logger.info(f"Starting Groq transcription ({self.model}): {audio_file_path} (Duration: {duration_seconds:.1f}s)", extra=FILE_ONLY)
        
        try:
            start_time = time.time()
            
            # Open and transcribe audio file. No language named: see DICTATION_LANGUAGES.
            with open(audio_file_path, "rb") as audio_file:
                transcription = self.client.audio.transcriptions.create(
                    file=audio_file,
                    model=self.model,
                    response_format="text"
                )
            
            elapsed = time.time() - start_time
            logger.info(f"Groq transcription successful in {elapsed:.2f}s", extra=FILE_ONLY)
            
            # Groq returns text directly when response_format="text"
            text = transcription.strip()
            logger.debug(f"Transcribed text ({len(text)} chars): {text[:100]}...")
            
            # Clean hallucinations
            text = self._clean_groq_hallucinations(text)
            # Clean fillers
            text = self._remove_spoken_fillers(text)

            return text
            
        except AuthenticationError as e:
            # Groq nests the error code under body['error']['code'], so top-level
            # body['code'] is None; match str(e) instead -- server behavior, not SDK version.
            detail = "expired" if "expired_api_key" in str(e) else "invalid"
            self._report_auth_failure("GROQ_API_KEY", detail)
            # DEBUG keeps the trace file-only so the [AUTH] line stands alone
            # on the console (#32)
            logger.debug(f"Error during Groq transcription: {e}", exc_info=True)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, "auth"
            return ""
        except Exception as e:
            logger.error(f"Error during Groq transcription: {e}", exc_info=True)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, _groq_error_reason(e)
            return ""

    def test_transcription(self, test_file_path: str) -> Optional[str]:
        """
        Test transcription with a specific file
        
        Args:
            test_file_path: Path to test audio file
            
        Returns:
            Transcribed text or None if failed
        """
        if not os.path.exists(test_file_path):
            logger.error(f"Test file not found: {test_file_path}")
            return None
        
        try:
            # Get audio duration for logging
            import soundfile as sf
            data, samplerate = sf.read(test_file_path)
            duration = len(data) / samplerate
            
            logger.info(f"Testing {self.get_name()} with file: {test_file_path} ({duration:.1f}s)")
            
            # Transcribe
            text = self.transcribe(test_file_path, duration)
            
            if text:
                logger.info(f"Groq test transcription successful: {len(text)} chars", extra=FILE_ONLY)
                return text
            else:
                logger.warning("Groq test transcription returned empty text")
                return None
                
        except Exception as e:
            logger.error(f"Groq test transcription failed: {e}", exc_info=True)
            return None


class SonioxAsyncTranscriber(AbstractTranscriber):
    """Handles transcription using Soniox Async REST API.

    Workflow: Upload file → Create transcription → Poll status → Get result, then
    the cleanup at Soniox, in a thread of its own once the text is returned (#345).
    Uses httpx, one client per transcribe() call, so all of a call's steps share one
    connection (#342) and the instance holds no state between calls. No Soniox SDK
    needed.
    Context feature enabled for better recognition of domain terms and proper nouns.

    Serves two callers from one class, parameterized by display_name -- exactly
    like GroqTranscriber: the selected 'soniox' slot passes its API_DISPLAY label
    for the console/footer wording, while the empty-live fallback keeps the more
    specific, version-neutral "Soniox async" in its own file logs (#212).
    """

    def __init__(self, display_name: str = "Soniox async"):
        """Initialize the transcriber with API key"""
        super().__init__()
        if not SONIOX_API_KEY:
            raise MissingAPIKeyError("SONIOX_API_KEY", "Soniox async transcriber")
        self.api_key = SONIOX_API_KEY
        self.display_name = display_name
        self.headers = {"Authorization": f"Bearer {self.api_key}"}
        logger.info(f"Soniox async transcriber initialized (model: {SONIOX_ASYNC_MODEL})", extra=FILE_ONLY)
        if SONIOX_CONTEXT:
            logger.info(f"Context enabled: {len(SONIOX_CONTEXT.get('terms', []))} terms", extra=FILE_ONLY)

    def get_name(self) -> str:
        """Get the name of this transcriber"""
        return self.display_name

    def transcribe(self, audio_file_path: str, duration_seconds: float, *,
                   error_sink: Optional['_ErrorTag'] = None) -> str:
        """Transcribe an audio file using Soniox Async REST API.

        Args:
            audio_file_path: Path to the audio file
            duration_seconds: Duration of the audio in seconds
            error_sink: Optional _ErrorTag the caller reads afterwards to learn
                that this call failed with a transport/API error instead of
                completing clean-but-empty (#141), with a coarse reason category
                (#138). Set on every error path (job status error, poll timeout,
                HTTP error, unexpected exception); never set on a completed run,
                however empty the text.

        Returns:
            Transcribed text
        """
        import httpx

        logger.info(f"Starting Soniox async transcription: {audio_file_path} "
                    f"(Duration: {duration_seconds:.1f}s)", extra=FILE_ONLY)

        file_id = None
        tx_id = None
        client = None
        start_time = time.time()

        try:
            # One client per call: every step below, the cleanup included, reuses
            # one connection instead of opening its own (#342). Built inside the
            # try, so a client that cannot be built fails like any request.
            client = httpx.Client(headers=self.headers)

            # Step 1: Upload file
            with open(audio_file_path, "rb") as f:
                resp = client.post(
                    f"{SONIOX_ASYNC_API_BASE}/v1/files",
                    files={"file": (os.path.basename(audio_file_path), f)},
                    timeout=_http_timeout(60)
                )
            resp.raise_for_status()
            file_id = resp.json()["id"]
            upload_time = time.time() - start_time
            logger.info(f"File uploaded in {upload_time:.2f}s, ID: {file_id}", extra=FILE_ONLY)

            # Step 2: Create transcription
            tx_config = {
                "model": SONIOX_ASYNC_MODEL,
                "file_id": file_id,
                "language_hints": DICTATION_LANGUAGES,
            }
            if SONIOX_CONTEXT:
                tx_config["context"] = SONIOX_CONTEXT

            resp = client.post(
                f"{SONIOX_ASYNC_API_BASE}/v1/transcriptions",
                json=tx_config,
                timeout=_http_timeout(30)
            )
            resp.raise_for_status()
            tx_id = resp.json()["id"]
            logger.info(f"Transcription created, ID: {tx_id}", extra=FILE_ONLY)

            # Step 3: Poll until completed
            for attempt in range(SONIOX_ASYNC_MAX_POLL_ATTEMPTS):
                resp = client.get(
                    f"{SONIOX_ASYNC_API_BASE}/v1/transcriptions/{tx_id}",
                    timeout=_http_timeout(15)
                )
                resp.raise_for_status()
                status = resp.json()["status"]

                if attempt % 10 == 0 and attempt > 0:
                    logger.debug(f"Polling attempt {attempt}: status={status}")

                if status == "completed":
                    logger.info(f"Transcription completed after {attempt} polls", extra=FILE_ONLY)
                    break
                elif status in ("error", "failed"):
                    # The API reference names "error" as the terminal status,
                    # the docs' error page "failed"; matching both beats polling
                    # an unrecognized terminal status into the full timeout
                    # (#141). The field is error_message, not "error"; the `or`
                    # also covers a null error_message.
                    error_msg = resp.json().get("error_message") or "Unknown error"
                    logger.error(f"{self.get_name()} transcription failed: {error_msg}")
                    if error_sink is not None:
                        error_sink.errored, error_sink.reason = True, "service-error"
                    return ""

                time.sleep(SONIOX_ASYNC_POLL_INTERVAL)
            else:
                logger.error(f"{self.get_name()} polling timeout after {SONIOX_ASYNC_MAX_POLL_ATTEMPTS} attempts")
                if error_sink is not None:
                    error_sink.errored, error_sink.reason = True, "service-error"
                return ""

            # Step 4: Get transcript
            resp = client.get(
                f"{SONIOX_ASYNC_API_BASE}/v1/transcriptions/{tx_id}/transcript",
                timeout=_http_timeout(15)
            )
            resp.raise_for_status()
            text = resp.json().get("text", "").strip()

            elapsed = time.time() - start_time
            logger.info(f"Soniox async transcription successful in {elapsed:.2f}s", extra=FILE_ONLY)
            logger.debug(f"Transcribed text ({len(text)} chars): {text[:100]}...")

            # Clean fillers
            text = self._remove_spoken_fillers(text)

            return text

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                self._report_auth_failure("SONIOX_API_KEY")
                # DEBUG keeps the trace file-only so the [AUTH] line stands
                # alone on the console (#32)
                logger.debug(f"Error during Soniox async transcription: {e}", exc_info=True)
            else:
                logger.error(f"Error during {self.get_name()} transcription: {_one_line_error(e)}", exc_info=True)
                if e.response.status_code == 400:
                    # #334: a 400 is Soniox rejecting the request, so the generic
                    # panel step ("investigate") needs something to find. Static
                    # text -- the error body is never parsed. Own record, FILE_ONLY:
                    # appended to the line above it would be ~260 bold red console
                    # characters, the flood #117/#124 removed.
                    logger.error(
                        "HTTP 400: Soniox rejected the request itself. Might be: "
                        "something in your personal settings (e.g. a hand-edited "
                        "vocabulary), an API change, or a temporary problem on "
                        "Soniox's side (worth waiting a few minutes).",
                        extra=FILE_ONLY)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, _http_status_reason(e.response.status_code)
            return ""
        except Exception as e:
            logger.error(f"Error during {self.get_name()} transcription: {_one_line_error(e)}", exc_info=True)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, _httpx_exc_reason(e)
            return ""

        finally:
            # Whatever this call created on Soniox's servers is deleted on every
            # path, but no longer before the text goes back (#345): a thread takes
            # over this call's client and sends the deletes, so the caller does not
            # wait for them. A transcription exists only with an uploaded file, so
            # file_id tells whether there is anything to delete.
            if file_id:
                try:
                    threading.Thread(target=self._delete_from_server,
                                     args=(client, tx_id, file_id),
                                     name=f"SonioxCleanup-{file_id}", daemon=False).start()
                except Exception:
                    # No thread to be had: clean up here, as before #345.
                    self._delete_from_server(client, tx_id, file_id)
            elif client is not None:
                client.close()

    def _delete_from_server(self, client, tx_id: Optional[str], file_id: str) -> None:
        """Thread body: delete what one transcribe() call created at Soniox -- the
        transcription, if there is one, then the uploaded file -- and close the
        call's client.

        The client is the call's own, handed over, so the deletes ride the
        connection every other step used (#342) instead of a new handshake. Each
        delete is tried even when the other failed: an account keeps at most 1,000
        files, and every upload left behind stays there for 30 days. No wait before
        them, unlike ElevenLabsTranscriber._delete_transcript; not a daemon, like
        it, so a normal exit waits for them -- usually done ~0.3 s after the text is
        returned, longer on a dead network, since SONIOX_ASYNC_DELETE_TIMEOUT_SECONDS
        applies per phase of each call. A hard end right after a dictation can
        still leave the upload behind."""
        try:
            if tx_id:
                client.delete(f"{SONIOX_ASYNC_API_BASE}/v1/transcriptions/{tx_id}",
                              timeout=SONIOX_ASYNC_DELETE_TIMEOUT_SECONDS)
                logger.debug(f"Transcription {tx_id} deleted from server")
        except Exception as e:
            logger.warning(f"Could not delete transcription: {e}")
        try:
            client.delete(f"{SONIOX_ASYNC_API_BASE}/v1/files/{file_id}",
                          timeout=SONIOX_ASYNC_DELETE_TIMEOUT_SECONDS)
            logger.debug(f"File {file_id} deleted from server")
        except Exception as e:
            logger.warning(f"Could not delete file: {e}")
        client.close()

    def test_transcription(self, test_file_path: str) -> Optional[str]:
        """Test transcription with a specific file"""
        if not os.path.exists(test_file_path):
            logger.error(f"Test file not found: {test_file_path}")
            return None

        try:
            import soundfile as sf
            data, samplerate = sf.read(test_file_path)
            duration = len(data) / samplerate

            logger.info(f"Testing {self.get_name()} with file: {test_file_path} ({duration:.1f}s)")

            text = self.transcribe(test_file_path, duration)

            if text:
                logger.info(f"Soniox async test transcription successful: {len(text)} chars", extra=FILE_ONLY)
                return text
            else:
                logger.warning(f"{self.get_name()} test transcription returned empty text")
                return None

        except Exception as e:
            logger.error(f"{self.get_name()} test transcription failed: {e}", exc_info=True)
            return None


class SonioxLiveTranscriber(AbstractTranscriber):
    """Live transcription over the Soniox WebSocket RT API: the audio goes out while the
    user speaks, so the text is there about half a second after the stop.

    One object is one recording (#251). The selected engine's own object never has a
    session: start_session() returns a new object for the recording that begins, and
    nothing is shared, so two dictations cannot touch each other however quickly the
    second follows.

    A session is one thread. It opens the connection, sends the chunks from the
    recorder's own list (as the crash file's writer does), collects the answers and
    closes the connection. The hotkeys and the recording loop never wait for it, and
    what is said before the connection stands waits in the list.

    The text counts only if Soniox confirmed the end after the whole recording was sent.
    Anything else -- no connection, a break, a stuck line -- yields "", and the caller
    takes the text from the saved file.
    """

    def __init__(self):
        """Initialize the transcriber with API key"""
        super().__init__()
        if not SONIOX_API_KEY:
            raise MissingAPIKeyError("SONIOX_API_KEY", "Soniox Live transcriber")
        self.api_key = SONIOX_API_KEY

        self._thread = None
        self._ws = None
        self._complete = threading.Event()  # set by transcribe(): no more audio will come
        self._over = threading.Event()      # the session has ended, in whatever way
        self._final_tokens = []
        self._finished = False              # Soniox confirmed the whole recording
        self._auth_error = False

        logger.info(f"Soniox Live transcriber initialized (model: {SONIOX_RT_MODEL})", extra=FILE_ONLY)
        if SONIOX_CONTEXT:
            logger.info(f"Context enabled: {len(SONIOX_CONTEXT.get('terms', []))} terms", extra=FILE_ONLY)

    def get_name(self) -> str:
        """Get the name of this transcriber"""
        return API_DISPLAY["soniox-live"]["label"]

    @property
    def is_live(self) -> bool:
        """This transcriber supports live audio streaming."""
        return True

    def start_session(self, frames: list, sample_rate: int = RATE) -> 'SonioxLiveTranscriber':
        """Start the live session of one recording and return its own object, at once.

        Args:
            frames: The recording's chunks (16-bit signed LE, mono). The recorder keeps
                appending to this list; the session only reads it.
            sample_rate: The rate to announce to Soniox. The self-test passes its file's,
                so the bytes are decoded at the rate they were authored at (#12).
        """
        live = type(self)()
        live._thread = threading.Thread(target=live._run_session, args=(frames, sample_rate),
                                        daemon=True, name="SonioxLive")
        live._thread.start()
        return live

    def _connect(self):
        from websockets.sync.client import connect

        logger.info(f"Opening WebSocket connection to {SONIOX_WS_URL}...", extra=FILE_ONLY)
        # The key authenticates the connection itself, so the config message
        # deliberately omits "api_key" -- Soniox deprecated that first-message
        # form and refuses it from 2027-01-15 (#341).
        return connect(
            SONIOX_WS_URL,
            additional_headers={"Authorization": f"Bearer {self.api_key}"},
            open_timeout=CONNECT_TIMEOUT_SECONDS,
            close_timeout=SONIOX_LIVE_CLOSE_TIMEOUT,
        )

    def _run_session(self, frames, sample_rate):
        """The session's thread, from the connect to the close."""
        import json

        config = {
            "model": SONIOX_RT_MODEL,
            "audio_format": "pcm_s16le",
            "num_channels": CHANNELS,
            "sample_rate": sample_rate,
            "language_hints": DICTATION_LANGUAGES,
            "enable_endpoint_detection": True,
        }
        if SONIOX_CONTEXT:
            config["context"] = SONIOX_CONTEXT
        config.update(soniox_live_endpointing_params())
        # What follows the last chunk: silence before the finalize helps the model's
        # accuracy, and "" ends the stream.
        silence = b'\x00' * (int(sample_rate * SONIOX_LIVE_FINALIZE_DELAY) * 2)
        ending = [silence, json.dumps({"type": "finalize"}), ""]

        sent = 0
        start_time = time.time()
        try:
            # First _ws, then _over; cancel_session() goes the other way round, so one of
            # the two always sees the other and no connection stays open.
            self._ws = self._connect()
            if self._over.is_set():
                return
            self._ws.send(json.dumps(config))
            logger.info(f"Soniox Live session started (connected in {time.time() - start_time:.2f}s)",
                        extra=FILE_ONLY)

            while not self._over.is_set():
                # Read before the list: once it is set, the list holds all there will be.
                complete = self._complete.is_set()
                wait = 0
                if sent < len(frames):
                    self._ws.send(frames[sent])
                    sent += 1
                elif complete and ending:
                    self._ws.send(ending.pop(0))
                else:
                    wait = SONIOX_LIVE_POLL_SECONDS
                # Also between two chunks of a backlog: "If the client stops reading, the
                # server closes the connection" (Soniox docs, real-time cadence).
                try:
                    msg = json.loads(self._ws.recv(timeout=wait))
                except TimeoutError:
                    continue

                if msg.get("error_code"):
                    self._report_error(msg)
                    break
                for token in msg.get("tokens", []):
                    if token.get("is_final") and token.get("text", "") not in ("<end>", "<fin>", ""):
                        self._final_tokens.append(token["text"])
                if msg.get("finished"):
                    self._finished = not ending     # else it confirms only a part
                    break
        except Exception as e:
            if not self._over.is_set():             # else cancel_session() caused it
                logger.error(f"Soniox Live session failed: {_one_line_error(e)}")
        finally:
            self._over.set()                        # first: the text need not wait for the close
            logger.info(f"Soniox Live session over ({sent} of {len(frames)} chunks sent, "
                        f"whole recording confirmed: {self._finished})", extra=FILE_ONLY)
            if self._ws is not None:
                self._ws.close()

    def _report_error(self, msg: dict) -> None:
        """Log the error message with which Soniox ends a session."""
        detail = f"Soniox Live error: {msg['error_code']} - {msg.get('error_message', 'Unknown error')}"
        if msg["error_code"] == 401:
            self._auth_error = True
            self._report_auth_failure("SONIOX_API_KEY")
            # DEBUG keeps the 401 detail file-only so the [AUTH] line stands
            # alone on the console (#32)
            logger.debug(detail)
        else:
            logger.error(detail)

    def cancel_session(self):
        """End the session without a text. Returns at once, whatever the network does.

        Not through ws.close(): it waits for the lock that a send stuck on a dead line
        holds. Taking the socket away ends that send, and the session's thread closes the
        rest. Both calls are needed: a stuck send wakes from shutdown() on Linux and from
        close() on Windows.
        """
        logger.info("Cancelling Soniox Live session", extra=FILE_ONLY)
        self._over.set()
        if self._ws is not None:        # else the thread sees _over once it is connected
            try:
                self._ws.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass                    # the connection is gone already
            self._ws.socket.close()

    def transcribe(self, audio_file_path: str, duration_seconds: float, *,
                   error_sink: Optional['_ErrorTag'] = None) -> str:
        """Finish the live session and return the text of the whole recording, or "",
        never a part of it (D-034, #251).

        Args:
            audio_file_path: Path to archived audio file (for logging only)
            duration_seconds: Duration of the recording
            error_sink: Optional _ErrorTag, set when the session breaks off here (auth on a
                401, else service-error). An empty live text always runs the async file
                lane, whose aggregate signal supersedes it -- so it is honest
                bookkeeping, not what feeds the verdict.
        """
        logger.info(f"Soniox Live: finalizing session "
                    f"(duration: {duration_seconds:.1f}s, audio archived at: {audio_file_path})", extra=FILE_ONLY)
        if self._thread is None or self._over.is_set():
            logger.warning("No active Soniox Live session to finalize")
            return ""

        start_time = time.time()
        self._complete.set()
        if not self._over.wait(SONIOX_LIVE_FINALIZE_TIMEOUT):
            logger.error(f"Soniox Live finalize timeout after {SONIOX_LIVE_FINALIZE_TIMEOUT}s")
            self.cancel_session()

        if not self._finished:
            if error_sink is not None:
                error_sink.errored = True
                error_sink.reason = "auth" if self._auth_error else "service-error"
            return ""

        text = self._remove_spoken_fillers("".join(self._final_tokens).strip())
        logger.info(f"Soniox Live transcription finalized in {time.time() - start_time:.2f}s", extra=FILE_ONLY)
        logger.debug(f"Transcribed text ({len(text)} chars): {text[:100]}...")
        return text

    def test_transcription(self, test_file_path: str) -> Optional[str]:
        """Test transcription by streaming a file at its own pace through a session."""
        if not os.path.exists(test_file_path):
            logger.error(f"Test file not found: {test_file_path}")
            return None

        try:
            import soundfile as sf
            from config import CHUNK
            data, samplerate = sf.read(test_file_path, dtype='int16')
            duration = len(data) / samplerate

            logger.info(f"Testing {self.get_name()} with file: {test_file_path} ({duration:.1f}s)")

            frames = []
            live = self.start_session(frames, samplerate)
            for i in range(0, len(data), CHUNK):
                frames.append(data[i:i + CHUNK].tobytes())
                # Not _over.wait(): on Windows it rounds up to steps of about 16 ms.
                time.sleep(CHUNK / samplerate)
                if live._over.is_set():
                    break                           # it broke off: no need to play the rest
            text = live.transcribe(test_file_path, duration)

            if text:
                logger.info(f"Soniox Live test transcription successful: {len(text)} chars", extra=FILE_ONLY)
                return text
            else:
                logger.warning("Soniox Live test transcription returned empty text")
                return None

        except Exception as e:
            logger.error(f"Soniox Live test transcription failed: {e}", exc_info=True)
            return None


class ElevenLabsTranscriber(AbstractTranscriber):
    """Handles transcription using the ElevenLabs Scribe v3 file API (#343).

    One request per recording: the file goes up and the finished transcript comes
    back in the same response. Uses httpx, one client per transcribe() call like
    SonioxAsyncTranscriber (#342), so the instance holds no state between calls --
    the parallel workers share it. ElevenLabs stores every transcript; a short
    thread of its own asks for its deletion ELEVENLABS_DELETE_DELAY_SECONDS after
    the text is returned (see _delete_transcript for why later, and why so).
    """

    def __init__(self, display_name: str = API_DISPLAY["elevenlabs"]["label"]):
        """Initialize the transcriber with API key"""
        super().__init__()
        if not ELEVENLABS_API_KEY:
            raise MissingAPIKeyError("ELEVENLABS_API_KEY", "ElevenLabs transcriber")
        self.display_name = display_name
        self.headers = {"xi-api-key": ELEVENLABS_API_KEY}
        logger.info(f"ElevenLabs transcriber initialized (model: {ELEVENLABS_MODEL})", extra=FILE_ONLY)
        if ELEVENLABS_KEYTERMS:
            logger.info(f"Keyterms enabled: {len(ELEVENLABS_KEYTERMS)} terms", extra=FILE_ONLY)

    def get_name(self) -> str:
        """Get the name of this transcriber"""
        return self.display_name

    def transcribe(self, audio_file_path: str, duration_seconds: float, *,
                   error_sink: Optional['_ErrorTag'] = None) -> str:
        """Transcribe an audio file using the ElevenLabs Scribe file API.

        Args:
            audio_file_path: Path to the audio file
            duration_seconds: Duration of the audio in seconds
            error_sink: Optional _ErrorTag the caller reads afterwards (#141), set
                with a coarse reason (#138) on every error path; never set on a
                completed run, however empty the text.

        Returns:
            Transcribed text
        """
        import httpx

        logger.info(f"Starting ElevenLabs transcription: {audio_file_path} "
                    f"(Duration: {duration_seconds:.1f}s)", extra=FILE_ONLY)

        tx_id = None
        client = None
        start_time = time.time()

        try:
            client = httpx.Client(headers=self.headers)
            form = {
                "model_id": ELEVENLABS_MODEL,
                "language_code": DICTATION_LANGUAGES[0],
                "secondary_language_codes": DICTATION_LANGUAGES[1:],
                "no_verbatim": ELEVENLABS_NO_VERBATIM,
                # Sent explicitly so a changed service default cannot add speaker
                # labels or "(laughter)" to an inserted text.
                "diarize": False,
                "tag_audio_events": False,
            }
            if ELEVENLABS_KEYTERMS:
                # A list goes out as one repeated form field per term.
                form["keyterms"] = ELEVENLABS_KEYTERMS
            with open(audio_file_path, "rb") as f:
                resp = client.post(
                    f"{ELEVENLABS_API_BASE}/v1/speech-to-text",
                    data=form,
                    files={"file": (os.path.basename(audio_file_path), f)},
                    timeout=_http_timeout(ELEVENLABS_TIMEOUT_SECONDS),
                )
            resp.raise_for_status()
            body = resp.json()
            tx_id = body.get("transcription_id")
            text = (body.get("text") or "").strip()

            elapsed = time.time() - start_time
            logger.info(f"ElevenLabs transcription successful in {elapsed:.2f}s", extra=FILE_ONLY)
            logger.debug(f"Transcribed text ({len(text)} chars): {text[:100]}...")

            return self._remove_spoken_fillers(text)

        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            detail = _elevenlabs_error_detail(e.response)
            reason = _elevenlabs_error_reason(status, detail)
            if reason == "auth":
                self._report_auth_failure("ELEVENLABS_API_KEY")
                # DEBUG keeps the trace file-only so the [AUTH] line stands
                # alone on the console (#32)
                logger.debug(f"Error during {self.get_name()} transcription: {e}", exc_info=True)
            else:
                logger.error(f"Error during {self.get_name()} transcription: {_one_line_error(e)}", exc_info=True)
            # What ElevenLabs said, file-only: the status line alone cannot tell a
            # used-up quota from a wrong key (both can be 401). The body names
            # neither the key nor any header.
            logger.error(f"ElevenLabs answered HTTP {status}: {detail.get('status', '-')}: "
                         f"{str(detail.get('message', '-'))[:200]}", extra=FILE_ONLY)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, reason
            return ""
        except Exception as e:
            logger.error(f"Error during {self.get_name()} transcription: {_one_line_error(e)}", exc_info=True)
            if error_sink is not None:
                error_sink.errored, error_sink.reason = True, _httpx_exc_reason(e)
            return ""

        finally:
            # Every answer with an id has a stored transcript, an empty one too.
            # Without an id there is nothing to delete: an error answer creates no
            # transcript, and after a timeout ElevenLabs may still finish one whose
            # id the tool never learns.
            if tx_id:
                try:
                    threading.Thread(target=self._delete_transcript, args=(tx_id,),
                                     name=f"ElevenLabsDelete-{tx_id}", daemon=False).start()
                except Exception as e:
                    logger.warning(f"Could not delete transcript {tx_id}: {e}")
            if client is not None:
                client.close()

    def _delete_transcript(self, tx_id: str) -> None:
        """Thread body: delete one stored transcript at ElevenLabs, after a wait.

        After the text is returned, like SonioxAsyncTranscriber's clean-up, but only
        after a wait the Soniox one does not need: ElevenLabs answers a DELETE sent right
        after the response with 200 and keeps the transcript all the same (measured
        2026-11-17, see ELEVENLABS_DELETE_DELAY_SECONDS), and a wait before the return
        would sit on every dictation. Its own client, since the request's one is
        closed by then. Not a daemon, though started from a daemon worker: a normal
        exit shortly after a dictation waits for this delete, typically ~2.5 s, with
        "Program ended" already logged and the hotkeys released -- longer on a dead
        network, since the call's timeout applies per phase (connect, send, read), not
        to the call as a whole. The status is logged, not read as success -- a
        premature DELETE got the same 200."""
        import httpx

        time.sleep(ELEVENLABS_DELETE_DELAY_SECONDS)
        client = None
        try:
            client = httpx.Client(headers=self.headers)
            resp = client.delete(
                f"{ELEVENLABS_API_BASE}/v1/speech-to-text/transcripts/{tx_id}",
                timeout=ELEVENLABS_DELETE_TIMEOUT_SECONDS,
            )
            logger.debug(f"Transcript {tx_id}: delete request sent, HTTP {resp.status_code}")
        except Exception as e:
            logger.warning(f"Could not delete transcript {tx_id}: {e}")
        finally:
            if client is not None:
                client.close()

    def test_transcription(self, test_file_path: str) -> Optional[str]:
        """Test transcription with a specific file"""
        if not os.path.exists(test_file_path):
            logger.error(f"Test file not found: {test_file_path}")
            return None

        try:
            import soundfile as sf
            data, samplerate = sf.read(test_file_path)
            duration = len(data) / samplerate

            logger.info(f"Testing {self.get_name()} with file: {test_file_path} ({duration:.1f}s)")

            text = self.transcribe(test_file_path, duration)

            if text:
                logger.info(f"{self.get_name()} test transcription successful: {len(text)} chars", extra=FILE_ONLY)
                return text
            else:
                logger.warning(f"{self.get_name()} test transcription returned empty text")
                return None

        except Exception as e:
            logger.error(f"{self.get_name()} test transcription failed: {e}", exc_info=True)
            return None


def engine_code(transcriber: AbstractTranscriber) -> str:
    """Stable filename token for the engine a transcriber represents (#62).

    Total by design: every carousel slot now maps straight from its type -- the
    'soniox' slot is a SonioxAsyncTranscriber, so its engine is statically known
    like every other slot's. The final branch is defensive completeness.
    """
    if isinstance(transcriber, SonioxLiveTranscriber):
        return ENGINE_TOKENS["soniox_live"]
    if isinstance(transcriber, GroqTranscriber):
        return (ENGINE_TOKENS["groq_large"] if transcriber.model == GROQ_LARGE_MODEL
                else ENGINE_TOKENS["groq_turbo"])
    if isinstance(transcriber, SonioxAsyncTranscriber):
        return ENGINE_TOKENS["soniox_async"]
    if isinstance(transcriber, ElevenLabsTranscriber):
        return ENGINE_TOKENS["elevenlabs_scribe"]
    return ENGINE_TOKENS["unknown"]


def create_transcriber(api_name: str) -> AbstractTranscriber:
    """
    Factory function to create transcriber instances

    Args:
        api_name: Name of the API to use ('elevenlabs', 'soniox-live', 'soniox',
                  'groq-large', or 'groq')

    Returns:
        Transcriber instance

    Raises:
        ValueError: If api_name is not supported
    """
    if api_name == "groq":
        return GroqTranscriber()
    elif api_name == "groq-large":
        return GroqTranscriber(model=GROQ_LARGE_MODEL, display_name=API_DISPLAY["groq-large"]["label"])
    elif api_name == "soniox":
        # The selected slot passes its API_DISPLAY label for the console/footer
        # wording; the same class also serves the empty-live fallback under its
        # own "Soniox async" name (#212).
        return SonioxAsyncTranscriber(display_name=API_DISPLAY["soniox"]["label"])
    elif api_name == "soniox-live":
        return SonioxLiveTranscriber()
    elif api_name == "elevenlabs":
        return ElevenLabsTranscriber()
    else:
        raise ValueError(f"Unknown API: {api_name}. Supported: elevenlabs, soniox-live, "
                         f"soniox, groq-large, groq")