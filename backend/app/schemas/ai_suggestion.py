from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.defect import Description


class SuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_id: UUID
    expected_version: Annotated[int, Field(gt=0, strict=True)]


class ObservationText(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    observations: Description
    suggested_category: Description | None
    draft_description: Description


class SuggestionDetails(ObservationText):
    id: UUID


class AcceptSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accepted"]
    description: Description


class DiscardSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["rejected"]
