"""Cloud Run entry point; HTTPS is terminated by the Cloud Run proxy."""

import logging
import os

import uvicorn

from .api import create_app
from .config import Settings

logger = logging.getLogger(__name__)


def main():
    settings = Settings(cloud_mode=True)
    if not settings.sandbox_mode and (
        not settings.supabase_url or not settings.supabase_publishable_key.get_secret_value()
    ):
        raise ValueError(
            "Cloud mode requires SHELFSIGHT_SUPABASE_URL and "
            "SHELFSIGHT_SUPABASE_PUBLISHABLE_KEY unless SHELFSIGHT_SANDBOX_MODE=true"
        )
    if settings.sandbox_mode:
        logger.warning("Judge sandbox is enabled: public isolated sessions are rate-limited")
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104
        port=int(os.environ.get("PORT", "8080")),
        workers=1,
        access_log=False,
        ws_max_size=7_100_000,
        ws_max_queue=1,
    )


if __name__ == "__main__":
    main()
