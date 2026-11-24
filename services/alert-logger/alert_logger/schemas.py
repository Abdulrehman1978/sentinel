"""Pydantic schemas matching the Alertmanager v4 webhook specification."""

from pydantic import BaseModel, Field


class AlertItem(BaseModel):
    """Single alert instance inside an Alertmanager notification."""

    status: str  # "firing" or "resolved"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: str
    endsAt: str | None = None
    generatorURL: str | None = None
    fingerprint: str | None = None


class AlertmanagerWebhookPayload(BaseModel):
    """Official Prometheus Alertmanager v4 webhook payload schema."""

    version: str = "4"
    groupKey: str | None = None
    truncatedAlerts: int = 0
    status: str  # "firing" or "resolved"
    receiver: str
    groupLabels: dict[str, str] = Field(default_factory=dict)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)
    externalURL: str | None = None
    alerts: list[AlertItem] = Field(default_factory=list)
