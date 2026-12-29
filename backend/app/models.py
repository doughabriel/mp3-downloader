"""Pydantic models for the Phase 2 API.

Kept in a single module for now; in Phase 3 we'll split the queue/playlist
payloads into a dedicated ``playlist`` module.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

BITRATES = ("128", "192", "256", "320")


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)

    @field_validator("url")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class ConvertRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    bitrate_kbps: str = Field(default="192", description="One of 128/192/320")
    clean_title: bool = Field(default=True, description="Strip promotional markers from title")
    download_dir: str = Field(default="", description="Destination folder for MP3 output")
    save_path_name: str | None = Field(
        default=None,
        description="Optional preferred file name (without extension).",
    )
    # Optional: YouTube video_id when converting a Spotify alternative selection
    youtube_video_id: str | None = Field(
        default=None,
        description="Specific YouTube video ID to use for Spotify content"
    )

    @field_validator("url")
    @classmethod
    def _strip_url(cls, v: str) -> str:
        return v.strip()

    @field_validator("bitrate_kbps")
    @classmethod
    def _bitrate(cls, v: str) -> str:
        v = v.strip()
        if v not in BITRATES:
            raise ValueError(f"bitrate_kbps must be one of {BITRATES}")
        return v


class PreviewOut(BaseModel):
    kind: str = Field(..., description="'video' or 'playlist'")
    video_id: str | None = None
    playlist_id: str | None = None
    title: str | None = None
    channel: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    description: str | None = None
    is_short: bool = False
    # Spotify-related fields (retrocompatible, optional)
    source_url: str | None = Field(None, description="Original Spotify URL when analyzing a Spotify link")
    is_spotify: bool = False
    # First 5 YouTube alternatives for Spotify track/album selection
    youtube_alternatives: list[dict] | None = Field(
        default=None,
        description="First 5 YouTube search results for Spotify tracks"
    )
    # Playlist-only fields, populated when kind == "playlist"
    playlist_title: str | None = None
    playlist_count: int | None = None
    playlist_items: list[dict] | None = None


class ConvertOut(BaseModel):
    ok: bool
    filename: str | None = None
    title: str | None = None
    channel: str | None = None
    bitrate_kbps: str | None = None
    duration_seconds: int | None = None
    has_cover: bool = False
    has_album: bool = False
    error_code: str | None = None
    error_message: str | None = None


class PlaylistConvertRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    bitrate_kbps: str = Field(default="192", description="One of 128/192/320")
    clean_title: bool = Field(default=True)
    # Optional: only these 1-based track indexes from the analyzed playlist.
    # None means "all tracks".
    track_indexes: list[int] | None = Field(default=None)

    @field_validator("url")
    @classmethod
    def _strip_url(cls, v: str) -> str:
        return v.strip()

    @field_validator("bitrate_kbps")
    @classmethod
    def _bitrate(cls, v: str) -> str:
        v = v.strip()
        if v not in BITRATES:
            raise ValueError(f"bitrate_kbps must be one of {BITRATES}")
        return v


class ManualPlaylistConvertRequest(BaseModel):
    """Start a playlist job from user-pasted tracks (Spotify fallback path).

    The pasted text is parsed ("Artist - Title | 3:42", CSV, or JSON array),
    each track is matched to a YouTube video, and a normal playlist job is
    created from the resulting items.
    """
    source_url: str = Field(..., min_length=5, max_length=2048)
    playlist_title: str | None = Field(default=None)
    bitrate_kbps: str = Field(default="192", description="One of 128/192/320")
    clean_title: bool = Field(default=True)
    manual_tracks: str = Field(..., min_length=1, max_length=2000000)

    @field_validator("bitrate_kbps")
    @classmethod
    def _bitrate(cls, v: str) -> str:
        v = v.strip()
        if v not in BITRATES:
            raise ValueError(f"bitrate_kbps must be one of {BITRATES}")
        return v
