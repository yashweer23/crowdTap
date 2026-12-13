from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Section = Literal["anomalies", "change_points", "lifecycle", "decay", "forecasting"]
Model = Literal["auto", "weekly_seasonal_naive", "last_value_naive", "ets", "sarima", "prophet", "xgboost"]


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ForecastOptions(Options):
    horizon: Literal[7, 30, 60, 90] = 30
    inspected_model: Model = "auto"
    advanced: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def enabled_model(self):
        if not self.advanced and self.inspected_model in ("prophet", "xgboost"):
            raise ValueError("Enable advanced forecasting to inspect this candidate.")
        return self


class CompareOptions(Options):
    mode: Literal["absolute", "indexed", "share"] = "absolute"
    correlation: Literal["levels", "changes"] = "levels"


class ReportRequest(Options):
    action_id: UUID
    snapshot_ids: list[UUID] = Field(min_length=1, max_length=5)
    title: str | None = Field(default=None, min_length=1, max_length=180)
    sections: list[Section] = Field(default_factory=list, max_length=5)
    similarity_id: UUID | None = None
    investigation_id: UUID | None = None
    event_start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    forecast: ForecastOptions | None = None
    comparison: CompareOptions | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value):
        if value is not None:
            value = " ".join(value.split())
            if not value:
                raise ValueError("A report title cannot be blank.")
        return value

    @model_validator(mode="after")
    def consistent(self):
        if len(set(self.snapshot_ids)) != len(self.snapshot_ids) or len(set(self.sections)) != len(self.sections):
            raise ValueError("Duplicate snapshots or sections.")
        if self.event_start:
            date.fromisoformat(self.event_start)
            if "decay" not in self.sections:
                raise ValueError("A spike date requires attention decay.")
        if self.forecast is not None and "forecasting" not in self.sections:
            raise ValueError("Forecast settings require forecasting.")
        if "forecasting" in self.sections and self.forecast is None:
            self.forecast = ForecastOptions()
        if len(self.snapshot_ids) > 1:
            if self.sections or self.investigation_id or self.similarity_id:
                raise ValueError("Comparison reports use the comparison section.")
            self.comparison = self.comparison or CompareOptions()
        elif self.comparison:
            raise ValueError("Comparison settings require multiple snapshots.")
        return self

    @property
    def included(self):
        if self.comparison:
            return ["comparison"]
        return (["explorer", *self.sections] + (["news"] if self.investigation_id else [])
                + (["similarity"] if self.similarity_id else []))

