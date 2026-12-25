from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    pin: str = Field(min_length=6, max_length=12)
    device_name: str = Field(default="This browser", min_length=1, max_length=80)
    device_credential: str | None = Field(default=None, max_length=128)


class RoomCreate(BaseModel):
    room_name: str = Field(min_length=1, max_length=80)


class InviteToken(BaseModel):
    token: str = Field(min_length=40, max_length=64)


class OfferMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["offer"]
    offer: dict[str, Any]

    @field_validator("offer")
    @classmethod
    def valid_offer(cls, value):
        if (
            value.get("type") != "offer"
            or not isinstance(value.get("sdp"), str)
            or not 0 < len(value["sdp"]) <= 65536
        ):
            raise ValueError("Invalid SDP offer")
        return value


class AnswerMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["answer"]
    answer: dict[str, Any]

    @field_validator("answer")
    @classmethod
    def valid_answer(cls, value):
        if (
            value.get("type") != "answer"
            or not isinstance(value.get("sdp"), str)
            or not 0 < len(value["sdp"]) <= 65536
        ):
            raise ValueError("Invalid SDP answer")
        return value


class CandidateMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["candidate"]
    candidate: dict[str, Any] | None

    @field_validator("candidate")
    @classmethod
    def valid_candidate(cls, value):
        if value is not None and (
            not isinstance(value.get("candidate"), str)
            or len(value["candidate"]) > 2048
        ):
            raise ValueError("Invalid ICE candidate")
        return value


class CallStartMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["call_start"]


class CallEndMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["call_end"]


class VideoRequestMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["video_request"]


class VideoResponseMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["video_response"]
    accepted: bool


class VideoCameraOffMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["video_camera_off"]


class RecordingRequestMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["recording_request"]


class RecordingResponseMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["recording_response"]
    accepted: bool


SignalMessage = Annotated[
    OfferMessage
    | AnswerMessage
    | CandidateMessage
    | CallStartMessage
    | CallEndMessage
    | VideoRequestMessage
    | VideoResponseMessage
    | VideoCameraOffMessage
    | RecordingRequestMessage
    | RecordingResponseMessage,
    Field(discriminator="type"),
]
signal_adapter = TypeAdapter(SignalMessage)
