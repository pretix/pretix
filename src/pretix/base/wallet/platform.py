from typing import TYPE_CHECKING

from django.utils.functional import classproperty
from django.utils.html import format_html
from django.utils.translation import gettext as _

from pretix.base.models import OrderPosition
from pretix.base.models.event import Event
from pretix.base.models.orders import Order
from pretix.base.models.wallet import WalletLayout, WalletPlatformLayout
from pretix.base.settings import SettingsSandbox
from pretix.base.signals import PluginAwareClassRegistry

if TYPE_CHECKING:
    from .style import PassStyle


class WalletPlatform:
    identifier: str
    name: str

    # TODO: register urls here?
    def __init__(self, event):
        self.event = event
        self.wallet_settings = SettingsSandbox("ticketoutput", "wallet", event)

    def is_enabled(self):
        if not self.wallet_settings.get("_enabled", as_type=bool):
            return False
        return True

    def is_available(self) -> bool:
        return True

    def is_available_for_position(self, op: OrderPosition):
        return op.generate_ticket and bool(self.get_layout(op))

    @classproperty
    def default_style(cls) -> None | str:  # noqa: N805
        return None

    def render_download_button(self) -> tuple[dict[str, str] | None, str]:
        """
        Render the download button that should be shown.

        returns: A tuple of (attr, content).
            attr: the html attributes that should be added to the button element as a dict[str, str] or None
            content: the content of the button
        """
        return None, format_html(
            '<span class="fa fa-download"></span> {}',
            _("Add to {wallet}").format(wallet=self.name),
        )

    def get_layout(self, op) -> WalletPlatformLayout | None:
        if hasattr(op.item, "walletlayout"):
            wallet_layout = op.item.walletlayout.layout
        else:
            try:
                wallet_layout = op.event.wallet_layouts.get(default=True)
            except WalletLayout.DoesNotExist:
                return None
        return wallet_layout.platform_layouts.filter(platform=self.identifier).first()

    def generate(self, position) -> str:
        """
        This method should generate the wallet pass and return a url the user should be sent
        to to retrieve that pass (e.g. via download or by redirecting to the wallet provider)

        .. note:: You should cache the generated files where possible and only regenerate
                  if the pass content has changed.
        """
        op_layout = self.get_layout(position)
        if not op_layout:
            raise ValueError(_("No layout defined for order position"))
        layout = op_layout.pass_layout
        return layout.generate(position)

    def generate_order(self, order: Order) -> str:
        """
        This method should generate the wallet passes for all positions in `order` and return
        a url the user should be sent to to retrieve them (e.g. via download or by redirecting
        to the wallet provider)

        .. note:: You should cache the generated files where possible and only regenerate
                  if the pass contents have changed.
        """
        raise NotImplementedError()

    def generate_preview(
        self, position: OrderPosition, layout: "PassStyle"
    ) -> str | tuple[str, str, bytes]:
        """
        This method should generate the wallet pass for `position` and either return a string containing
        a url the user should be sent to or a a tuple of an extension (str), a mimetype (str) and the data
        (bytes) for a file that should be downloaded to the user.
        """
        raise NotImplementedError()


class WalletPlatformRegistry(PluginAwareClassRegistry[WalletPlatform]):
    base_class = WalletPlatform

    def __init__(self):
        super().__init__({"identifier": lambda o: o.identifier})

    def filter(
        self, *, available_in: Event | None = None, active_in=None, **kwargs
    ):
        result = super().filter(active_in=active_in, **kwargs)
        if available_in:
            result = (
                (entry, meta)
                for entry, meta in result
                if entry(available_in).is_available()
            )
        return result
