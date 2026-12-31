"""Flags for auto-answering information requests and for the demo's mock webhook. Both are OFF by default.

Kept apart from app/core/config.py so that file did not have to change. Reads the environment and .env, like it does.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class TrackBSettings(BaseSettings):
    AUTO_RESOLVE_INFO_ENABLED: bool = False     # answer "which department / how long" questions without an officer
    MOCK_WEBHOOK_ENABLED: bool = False          # serve /api/mock/department-webhook and send demo webhooks to WEBHOOK_URL

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


flags = TrackBSettings()
