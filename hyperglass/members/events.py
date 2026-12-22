"""Tell a webhook what happened to the members."""

# Standard Library
import typing as t
import asyncio
from datetime import datetime, timezone

# Project
from hyperglass.log import log
from hyperglass.external.webhooks import Webhook

if t.TYPE_CHECKING:
    # Project
    from hyperglass.models.config.logging import Http

    # Local
    from .registry import Event, Registry

__all__ = ("format_event", "send_events")

LABELS = {
    "registered": "registered",
    "approved": "was approved",
    "blocked": "was blocked",
    "unblocked": "was unblocked",
    "down": "is down",
    "back": "is back",
    "removed": "was removed",
    "unreachable": "can't be reached by the portal",
    "reachable": "can be reached again",
    "maintenance": "is in maintenance",
    "maintenance_ended": "is out of maintenance",
}


def format_event(event: "Event", provider: str) -> t.Dict[str, t.Any]:
    """Render an event for a webhook provider."""
    text = f"{event.name} {LABELS.get(event.kind, event.kind)}"
    if event.detail:
        text = f"{text}: {event.detail}"
    if provider == "slack":
        # The characters Slack reads as markup, such as a mention of a whole channel.
        for char, entity in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
            text = text.replace(char, entity)
        return {"text": text}
    if provider == "msteams":
        card = {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": [{"type": "TextBlock", "text": text, "wrap": True}],
        }
        return {
            "type": "message",
            "attachments": [
                {"contentType": "application/vnd.microsoft.card.adaptive", "content": card}
            ],
        }
    return {
        "event": event.kind,
        "member": event.member,
        "name": event.name,
        "detail": event.detail,
        "text": text,
        "timestamp": datetime.fromtimestamp(event.at, timezone.utc).isoformat(),
    }


async def send_events(registry: "Registry", config: "Http") -> None:
    """Deliver the waiting events in order. Those left after a failure wait for the next run."""
    events = await asyncio.to_thread(registry.unsent)
    if not events:
        return
    hook = Webhook(config)
    try:
        for event in events:
            await hook.post(format_event(event, config.provider))
            await asyncio.to_thread(registry.sent, event)
    except Exception as error:  # noqa: BLE001 - a webhook must not stop the checks
        log.bind(destination=config.provider, error=str(error)).error(
            "Can't send the members' events: the next check tries again"
        )
    finally:
        await hook._asession.aclose()
