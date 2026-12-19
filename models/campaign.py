"""
Persistent Campaign and Run management models for Project 07 Red Analytics.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


class CampaignStatusEnum(str, Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class RunStatusEnum(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class CampaignRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: CampaignStatusEnum = CampaignStatusEnum.ACTIVE
    is_legacy: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(..., min_length=1)
    campaign_id: str = Field(..., min_length=1)
    scenario_id: Optional[str] = None
    scenario_name: Optional[str] = None
    run_name: Optional[str] = None
    status: RunStatusEnum = RunStatusEnum.CREATED
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    config_snapshot: Dict[str, Any] = Field(default_factory=dict)
    final_outcome: Optional[str] = None
    is_legacy: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)
