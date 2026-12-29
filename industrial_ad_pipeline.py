# -*- coding: utf-8 -*-
"""兼容入口。模式 C 三分镜装配线已迁到 multishot_ad_engine。"""

from multishot_ad_engine import *  # noqa: F401,F403
from multishot_ad_engine import (  # noqa: F401
    CHIME_AT,
    PEAK_DB_MAX,
    PEAK_DB_MIN,
    SNAP_AT,
    default_charger_voiceover,
    detect_ffmpeg,
    measure_media_audio,
    normalize_charger_duration,
    probe_video_duration,
    run_industrial_charging_station_pipeline,
    run_mode_c_industrial_charger_pipeline,
    run_multishot_ad_pipeline,
)
