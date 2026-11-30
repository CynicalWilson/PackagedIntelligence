"""PackagedIntelligence: a local LLM (Gemma 4 E2B) shared by every app on the PC.

    import packaged_intelligence as pi
    ai = pi.connect(app_id="my-app", bundle_dir="pi")
    ai.chat("Hello!")
"""
from .client import NOT_IN_DOCUMENT, Answer, Choice, Client, ToolCall, connect
from .dates import find_dates, ground_dates, today_line
from .errors import HostUnavailable, PIError, RequestFailed
from .host import home

__version__ = "0.1.3"
__all__ = ["connect", "Client", "Choice", "ToolCall", "Answer", "NOT_IN_DOCUMENT", "ground_dates", "find_dates",
           "today_line", "PIError", "HostUnavailable", "RequestFailed", "home"]
