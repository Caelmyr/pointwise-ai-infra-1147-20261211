"""SQLite persistence visible to local and HTTP desks."""
from .collections import catalog, last_events, location, recorded_actions
from .history import all_events, event_page, integrity, reconstruction, selection
from .store import Vault, empty
