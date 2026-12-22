"""Speech to text on this server (Perintah suara I3): faster-whisper, CPU, Indonesian.

The model files are downloaded once by the Owner (docs/business/perintah_suara.md) into AIOS_VOICE_MODEL_DIR;
nothing is fetched while running and no sound leaves the server. The model is loaded on the first voice
message and kept. Sound is decoded with PyAV (Telegram .ogg, iPhone .m4a, browser .webm, .mp3, .wav).
"""
import io
import os

from core.app.voice import HINT, MAX_SECONDS, NOT_INSTALLED, TOO_LONG, UNREADABLE, VoiceError

RATE = 16000
DEFAULT_DIR = "/opt/aios/data/models/whisper-small"


def decode(data, max_seconds=MAX_SECONDS, too_long=TOO_LONG):
    """Mono 16 kHz float32 samples of a sound file (or a video's sound, I6); VoiceError when it is not sound or
    longer than max_seconds."""
    try:
        import av
        import numpy
    except ImportError as error:
        raise VoiceError(NOT_INSTALLED) from error
    parts, count = [], 0
    try:
        with av.open(io.BytesIO(data)) as container:
            if not container.streams.audio:
                raise VoiceError(UNREADABLE)
            resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
            for frame in container.decode(audio=0):
                for piece in resampler.resample(frame):
                    samples = piece.to_ndarray().reshape(-1)
                    count += len(samples)
                    if count > max_seconds * RATE:
                        raise VoiceError(too_long)
                    parts.append(samples)
            for piece in resampler.resample(None):
                parts.append(piece.to_ndarray().reshape(-1))
    except VoiceError:
        raise
    except Exception as error:
        raise VoiceError(UNREADABLE) from error
    if not parts:
        return numpy.zeros(0, dtype=numpy.float32)
    return numpy.concatenate(parts).astype(numpy.float32) / 32768.0


class WhisperEngine:
    def __init__(self, model_dir=None, threads=2):
        self.model_dir, self.threads = model_dir or DEFAULT_DIR, threads
        self._model = None

    def installed(self):
        return os.path.isfile(os.path.join(self.model_dir, "model.bin"))

    def _loaded(self):
        if self._model is None:
            if not self.installed():
                raise VoiceError(NOT_INSTALLED)
            try:
                from faster_whisper import WhisperModel
            except ImportError as error:
                raise VoiceError(NOT_INSTALLED) from error
            self._model = WhisperModel(self.model_dir, device="cpu", compute_type="int8",
                                       cpu_threads=self.threads, local_files_only=True)
        return self._model

    def __call__(self, data):
        model = self._loaded()
        samples = decode(data)
        if len(samples) < RATE // 4:
            return ""
        segments, _ = model.transcribe(samples, language="id", beam_size=5, vad_filter=True,
                                       initial_prompt=HINT, condition_on_previous_text=False)
        return " ".join(segment.text.strip() for segment in segments)

    def video(self, data, max_seconds, too_long):
        """The spoken words of a video (I6): any language Whisper hears, no business hint, a lighter search
        (beam 1) so a long video takes minutes, not hours."""
        model = self._loaded()
        samples = decode(data, max_seconds, too_long)
        if len(samples) < RATE:
            return ""
        segments, _ = model.transcribe(samples, beam_size=1, vad_filter=True, condition_on_previous_text=False)
        return " ".join(segment.text.strip() for segment in segments)
