"""Plain-language company summaries by Claude. Runs only when the user asks for one."""
import json

import anthropic

MODEL = "claude-opus-5-6"
INSTRUCTIONS = """You explain companies to an ordinary investor in plain English.
Use only the figures in the message. Do not add facts, news or numbers from memory.
A null figure is unknown: say so if it matters, and never guess it.
Growth, returns, yields and volatility are percentages.
Write at most 250 words of Markdown under these headings:
### In short
### Strengths
### Risks
### What to check next
Do not advise buying, selling or holding, and do not predict the price."""


class SummaryError(Exception):
    """A message that can be shown to the user."""


class NotSetUp(SummaryError):
    """No Claude sign-in or API key was found."""


def summarise(facts: dict, client=None) -> str:
    try:
        client = client or anthropic.Anthropic()
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            output_config={"effort": "medium"},
            system=INSTRUCTIONS,
            messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
            # If a safety check wrongly declines, another Claude model answers instead.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except TypeError as error:
        if "authentication" not in str(error):
            raise
        raise NotSetUp from None
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise SummaryError("Your Claude sign-in or API key was not accepted.") from None
    except anthropic.RateLimitError:
        raise SummaryError("Claude is busy or your usage limit is reached. Try again later.") from None
    except anthropic.APIStatusError as error:
        raise SummaryError(f"Claude could not write the summary: {error.message}") from None
    except anthropic.APIConnectionError:
        raise SummaryError("Could not reach Claude. Check your internet connection.") from None
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if response.stop_reason != "end_turn" or not text:
        raise SummaryError("Claude did not finish the summary. Try again.")
    return text
