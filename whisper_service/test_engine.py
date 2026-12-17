"""Run with: python -m unittest discover whisper_service"""
import inspect
import unittest
from types import SimpleNamespace as NS

from engine import options, settings, transcribe


class Fake:
    def __init__(self, languages):
        self.languages, self.calls = list(languages), []

    def transcribe(self, audio, **kwargs):
        self.calls.append(kwargs)
        word = NS(word=" am", start=0.1, end=0.3, probability=0.9)
        segment = NS(text=" I am", start=0.0, end=0.3, avg_logprob=-0.2, no_speech_prob=0.01, words=[word])
        return iter([segment]), NS(language=self.languages.pop(0), language_probability=0.8)


class EngineTest(unittest.TestCase):
    def test_transcribes_never_translates_and_keeps_word_times(self):
        model = Fake(["en"])
        result = transcribe(model, b"wav", settings({}))
        self.assertEqual(model.calls[0]["task"], "transcribe")
        self.assertIsNone(model.calls[0]["initial_prompt"])
        self.assertFalse(model.calls[0]["vad_filter"])
        self.assertEqual(result["words"], [{"word": "am", "startMs": 100, "endMs": 300, "probability": 0.9}])

    def test_other_script_languages_are_decoded_again_as_hindi(self):
        model = Fake(["ur", "hi"])
        transcribe(model, b"wav", settings({}))
        self.assertEqual([c["language"] for c in model.calls], [None, "hi"])

    def test_options_exist_in_installed_faster_whisper(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            self.skipTest("faster-whisper is not installed")
        known = inspect.signature(WhisperModel.transcribe).parameters
        self.assertEqual(set(options(settings({}), None)) - set(known), set())


if __name__ == "__main__":
    unittest.main()
