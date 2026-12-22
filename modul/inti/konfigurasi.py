import base64
import copy
from difflib import SequenceMatcher
import hashlib
import hmac
import json
import math
import numbers
import os
import re
import tempfile
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from functools import lru_cache
from html import escape
from io import BytesIO
from textwrap import dedent


import pandas as pd
import requests
import sqlparse
import streamlit as st
from sqlparse.tokens import Comment
import schedule_entry as _schedule_entry
from shared_helpers import (
    DEFAULT_BRAND_NAMES,
    file_mtime as _file_mtime,
    format_dataframe_dates_for_display,
    hash_pin as _hash_pin,
    is_same_team_reference as _is_same_team_reference,
    location_columns as _location_columns,
    named_column as _named_column,
    normalize_text,
    parsed_schedule_date as _parsed_schedule_date,
    write_atomically as _write_atomically,
    write_dataframe_atomic,
    write_json_atomic,
)
st.set_page_config(
    page_title="Ayu Agency | Laporan & Monitoring SPG",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded",
)


QUEUE_FILE_PATH = "supabase_entry_sync_queue.json"
