"""
Centralised configuration loaded from environment variables.

For local development create a .env file in the project root; in production
the variables should be injected by the runtime (Cloud Run, etc.).

Secret Manager integration: if GCP_PROJECT is set and the variable
BQ_DATASET / BQ_TABLE are not overridden, the app will use the defaults below.
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- GCP ---
    gcp_project:    str  = "my-gcp-project"
    gcp_location:   str  = "us-central1"

    # --- Vertex AI ---
    gemini_model:   str  = "gemini-1.5-flash"

    # --- BigQuery ---
    bq_dataset:     str  = "document_parser"
    bq_table:       str  = "parse_log"

    # --- Retry ---
    llm_max_retries:  int   = 5
    llm_base_delay:   float = 1.0
    llm_max_delay:    float = 60.0

    # --- App ---
    log_level:      str  = "INFO"
    app_env:        str  = "development"   # development | production


settings = Settings()
