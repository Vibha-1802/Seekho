"""Shape of POST /api/analyse."""
from typing import Any, Optional

from pydantic import BaseModel


class AnalysisResponse(BaseModel):
    recording_id: str
    attempt_id: str
    audio_metadata: dict
    transcription_metadata: dict
    english_grammar_analysis: dict
    mathematical_speech_analysis: dict
    hindi_english_analysis: dict
    semantic_analysis: dict
    thought_map: list
    behavioural_observations: dict
    feature_vector: dict
    conditional_proportions: dict
    bayesian_estimates: dict
    learner_support_indices: dict
    evidence_coverage: dict
    support_profile: dict
    learning_progression: dict
    communication_strengths: list
    recommended_learning_opportunity: Optional[Any]
    unavailable_features: list
    limitations: list
    processing_times: dict
    module_errors: dict
    feedback: dict
    llm: dict
    guard_log: list
    tokens: list
    progress_comparison: dict = {}
    practice_selection: dict = {}
    games: dict = {}
    answer_check: dict = {}
