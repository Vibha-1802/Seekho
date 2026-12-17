"""What the one LLM call must return. Missing sections default to empty."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class TokenLabel(BaseModel):
    i: int
    lang: Literal["english", "hindi", "shared", "proper", "ambiguous", "unknown", "filler"]
    pos: Literal["noun", "verb", "other"] = "other"


class Sentence(BaseModel):
    start: int
    end: int
    kind: Literal["complete", "natural_fragment", "abandoned"] = "complete"
    language: Literal["english", "hindi", "mixed"] = "mixed"


class Pattern(BaseModel):
    category: Literal["articles", "subject_verb_agreement", "tense", "prepositions", "sentence_structure",
                      "word_choice", "hindi_influence", "incomplete_sentence", "other_grammar"]
    concept_id: str
    original: str
    suggested: str
    explanation: str
    affects_communication: bool = False
    uncertain: bool = False


class Thought(BaseModel):
    topic: Literal["name", "hometown", "education", "family", "interests", "skills", "experience", "ambitions", "other"]
    original: str
    meaning: str
    language: Literal["english", "hindi", "mixed"] = "mixed"
    complete: bool = True
    clear: bool = True
    uncertain: bool = False


class Judgement(BaseModel):
    value: str
    evidence: str = ""


class Event(BaseModel):
    type: Literal["self_correction", "false_start", "abandoned_sentence", "not_know_english", "help_request",
                  "vocabulary_help_request", "fluency_request", "apology", "harder_exercise_request",
                  "lack_of_confidence", "reassurance_request", "retrieval_difficulty", "repeated_construction",
                  "filler"]
    quote: str
    resolved: bool = False


class Strength(BaseModel):
    text: str
    evidence: str = ""


class Bridge(BaseModel):
    hindi: str
    english: str


class Fix(BaseModel):
    original: str
    suggested: str
    why: str = ""
    why_simple: str = ""


class ConceptCheck(BaseModel):
    concept_id: str
    had_opportunity: bool
    used_correctly: bool = False


class WordCheck(BaseModel):
    word: str
    had_opportunity: bool
    reused: bool = False


class Rethought(BaseModel):
    previous_id: int
    current_id: int
    against: Literal["previous", "first"] = "previous"
    meaning_kept: bool
    information_changed: bool = False


class HindiText(BaseModel):
    """The same explanations in simple Hindi. English target phrases are added by code."""
    strength: str = ""
    why: str = ""
    next_step: str = ""


class Alternative(BaseModel):
    word: str
    options: list[str] = Field(default_factory=list)


class PracticeMaterial(BaseModel):
    alternatives: list[Alternative] = Field(default_factory=list)
    idea_prompts: list[str] = Field(default_factory=list)
    example_sentences: list[str] = Field(default_factory=list)


class Analysis(BaseModel):
    token_labels: list[TokenLabel] = Field(default_factory=list)
    sentences: list[Sentence] = Field(default_factory=list)
    patterns: list[Pattern] = Field(default_factory=list)
    thoughts: list[Thought] = Field(default_factory=list)
    intent: Optional[Judgement] = None
    relevance: Optional[Judgement] = None
    clarity: Optional[Judgement] = None
    communication_success: Optional[Judgement] = None
    coherence: Optional[Judgement] = None
    organisation: Optional[Judgement] = None
    strengths: list[Strength] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    strength_line: str = ""
    bridge: Optional[Bridge] = None
    one_fix: Optional[Fix] = None
    upgraded_answer: str = ""
    next_step: str = ""
    next_step_simple: str = ""
    concept_checks: list[ConceptCheck] = Field(default_factory=list)
    word_checks: list[WordCheck] = Field(default_factory=list)
    rethought: list[Rethought] = Field(default_factory=list)
    hindi: Optional[HindiText] = None
    practice: Optional[PracticeMaterial] = None
