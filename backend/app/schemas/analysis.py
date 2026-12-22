"""Schemas the LLM must answer in. All fields required, no extras."""

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

DimensionName = Literal[
    "Equipment and Infrastructure",
    "Trainers and Staff Behaviour",
    "Cleanliness and Hygiene",
    "Pricing and Membership",
    "Crowd and Waiting Time",
    "Training Quality",
    "Group Classes and Activities",
    "Gym Environment and Atmosphere",
    "Safety and Maintenance",
    "Overall Experience",
]
DIMENSIONS: tuple[str, ...] = get_args(DimensionName)

Sentiment = Literal["positive", "negative", "neutral", "mixed"]
SENTIMENTS: tuple[str, ...] = get_args(Sentiment)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DimensionMatch(Strict):
    name: DimensionName
    evidence: str


class ReviewDimensions(Strict):
    id: int
    dimensions: list[DimensionMatch]


class ClassificationResponse(Strict):
    results: list[ReviewDimensions]


class DimensionSentiment(Strict):
    dimension: DimensionName
    sentiment: Sentiment
    evidence: str


class ReviewSentiments(Strict):
    id: int
    sentiments: list[DimensionSentiment]


class SentimentResponse(Strict):
    results: list[ReviewSentiments]


class Point(Strict):
    text: str
    review_ids: list[str] = Field(max_length=15)


class DimensionSummary(Strict):
    summary: str
    appreciated: list[Point]
    complaints: list[Point]
    observations: list[Point]
    patterns: list[Point]


class OverallReport(Strict):
    perception: str
    strengths: list[Point]
    weaknesses: list[Point]
    frequent_complaints: list[Point]
    improvement_areas: list[Point]
    satisfaction_patterns: list[Point]
    recommendations: list[Point]
