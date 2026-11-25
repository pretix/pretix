from typing import Iterable

from pretix.base.models import Event

from .platform import WalletPlatform, WalletPlatformRegistry
from .style import PassStyle, PassStyleRegistry

wallet_platform_registry = WalletPlatformRegistry()
pass_style_registry = PassStyleRegistry()


def get_available_platforms(
    event: Event, show_disabled: bool = False
) -> Iterable[WalletPlatform]:
    if not show_disabled and not event.settings.ticket_wallet_enabled:
        return []

    for p, _ in wallet_platform_registry.filter(active_in=event):
        platform = p(event)
        if platform.is_available():
            yield platform


def get_platform(
    event: Event, platform: str, show_disabled: bool
) -> WalletPlatform | None:
    for p in get_available_platforms(event, show_disabled):
        if p.identifier == platform:
            return p


__all__ = [
    "get_available_platforms",
    "get_platform",
    "pass_style_registry",
    "PassStyle",
    "wallet_platform_registry",
    "WalletPlatform",
]
