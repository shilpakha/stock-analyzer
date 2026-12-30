"""Whether this is the public demo. Only demo_app.py turns it on.

The demo uses made-up companies (sample_data.py), keeps each visitor's changes in their own
session instead of a file, and has no AI, news or Telegram.
"""
import os

ON = os.environ.get("STOCK_ANALYZER_DEMO") == "1"
