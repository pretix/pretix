from django.contrib.staticfiles import finders
from django.core.files import File
from django.dispatch import receiver

from pretix.base.i18n import (
    FormattingLocalizableString, GettextLocalizableString, LocalizableDatetime,
)
from pretix.base.models.event import Event
from pretix.base.signals import register_wallet_placeholders
from pretix.base.templatetags.money import money_filter
from pretix.multidomain.urlreverse import eventreverse_absolute

from .base import (
    BaseWalletPlaceholder, FunctionalContextTransformation,
    FunctionalWalletTextPlaceholder, WalletPlaceholderRenderer,
)


def get_wallet_placeholder_renderer(**kwargs):
    return WalletPlaceholderRenderer(
        **kwargs,
        transformations=[
            # TODO: make this extendable via signal?
            FunctionalContextTransformation(
                "item", {"order_position"}, lambda order_position: order_position.item
            ),
            FunctionalContextTransformation(
                "order", {"order_position"}, lambda order_position: order_position.order
            ),
            FunctionalContextTransformation(
                "event", {"order"}, lambda order: order.event
            ),
            FunctionalContextTransformation(
                "organizer", {"event"}, lambda event: event.organizer
            ),
            FunctionalContextTransformation(
                "subevent_or_event",
                {"order_position"},
                lambda order_position: order_position.subevent
                or order_position.order.event,
            ),
            FunctionalContextTransformation(
                "seat",
                {"order_position"},
                lambda order_position: (
                    order_position.seat if order_position.seat_id else None
                ),
            ),
        ],
    )


def get_wallet_placeholders(event) -> dict[str, dict[str, BaseWalletPlaceholder]]:
    placeholders = {"text": {}, "image": {}}
    for r, ps in register_wallet_placeholders.send(sender=event):
        for placeholder in ps:
            placeholders[placeholder.content_type][placeholder.identifier] = placeholder
    return placeholders


def get_static_file(name) -> File | None:
    path: str | None = finders.find(name)  # type: ignore
    if not path:
        return
    return File(open(path, "rb"))


def admission(subevent_or_event):
    return (
        LocalizableDatetime(
            subevent_or_event.date_admission.astimezone(subevent_or_event.timezone),
            "SHORT_DATETIME_FORMAT",
        )
        if subevent_or_event.date_admission
        else None
    )


def date_from(subevent_or_event):
    return LocalizableDatetime(
        subevent_or_event.date_from.astimezone(subevent_or_event.timezone),
        "SHORT_DATETIME_FORMAT",
    )


def admission_or_date_from(subevent_or_event):
    return admission(subevent_or_event) or date_from(subevent_or_event)


def website(order_position, order):
    if order_position.subevent:
        return eventreverse_absolute(
            order.event,
            "presale:event.index",
            {"subevent": order_position.subevent.pk},
        )
    else:
        return eventreverse_absolute(order.event, "presale:event.index")


@receiver(
    register_wallet_placeholders,
    dispatch_uid="plugin_wallet_register_wallet_placeholders",
)
def base_text_placeholders(sender: Event, **kwargs):
    return [
        FunctionalWalletTextPlaceholder(
            "organizer",
            GettextLocalizableString.gettext("Organizer"),
            {"organizer"},
            lambda organizer: organizer.name,
            control_label=GettextLocalizableString.gettext("Organizer Name"),
            group=GettextLocalizableString.gettext("Organizer"),
        ),
        FunctionalWalletTextPlaceholder(
            "organizer_contact",
            GettextLocalizableString.gettext("Organizer Contact"),
            {"event"},
            lambda event: event.settings.contact_mail,
            "contact@example.com",
            group=GettextLocalizableString.gettext("Organizer"),
        ),
        FunctionalWalletTextPlaceholder(
            "event",
            GettextLocalizableString.gettext("Event"),
            {"event"},
            lambda event: event.name,
            group=GettextLocalizableString.gettext("Event"),
        ),
        FunctionalWalletTextPlaceholder(
            "event_slug",
            GettextLocalizableString.gettext("Event Slug"),
            {"event"},
            lambda event: event.slug,
            group=GettextLocalizableString.gettext("Event"),
        ),
        FunctionalWalletTextPlaceholder(
            "admission",
            GettextLocalizableString.gettext("Admission"),
            {"subevent_or_event"},
            admission,
            date_from,
            group=GettextLocalizableString.gettext("Event"),
        ),
        FunctionalWalletTextPlaceholder(
            "date_from",
            GettextLocalizableString.gettext("Begin"),
            {"subevent_or_event"},
            date_from,
            group=GettextLocalizableString.gettext("Event"),
        ),
        FunctionalWalletTextPlaceholder(
            "admission_or_date_from",
            GettextLocalizableString.gettext("Admission or Date From"),
            {"subevent_or_event"},
            admission_or_date_from,
            group=GettextLocalizableString.gettext("Event"),
        ),
        FunctionalWalletTextPlaceholder(
            "order",
            GettextLocalizableString.gettext("Order Code"),
            {"order"},
            lambda order: order.code,
            group=GettextLocalizableString.gettext("Order"),
        ),
        FunctionalWalletTextPlaceholder(
            "total",
            GettextLocalizableString.gettext("Order Total"),
            {"event", "order"},
            lambda event, order: money_filter(order.total, event.currency),
            group=GettextLocalizableString.gettext("Order"),
        ),
        FunctionalWalletTextPlaceholder(
            "order_email",
            GettextLocalizableString.gettext("Order Email"),
            {"order"},
            lambda order: order.email,
            group=GettextLocalizableString.gettext("Order"),
        ),
        FunctionalWalletTextPlaceholder(
            "price",
            GettextLocalizableString.gettext("Product Price"),
            {"event", "order_position"},
            lambda event, order_position: money_filter(
                order_position.price, event.currency
            ),
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "secret",
            GettextLocalizableString.gettext("Order Secret (QR-Code-Content)"),
            {"order_position"},
            lambda order_position: order_position.secret,
            group=GettextLocalizableString.gettext("Order"),
        ),
        FunctionalWalletTextPlaceholder(
            "item",
            GettextLocalizableString.gettext("Product Name"),
            {"item"},
            lambda item: item.name,
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "item_description",
            GettextLocalizableString.gettext("Product description"),
            {"item"},
            lambda item: item.description,
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "item_with_variation",
            GettextLocalizableString.gettext("Product and variation name"),
            {"order_position"},
            lambda order_position: (
                FormattingLocalizableString(
                    "{name} - {variation}",
                    name=order_position.item.name,
                    variation=order_position.variation.value,
                )
                if order_position.variation
                else order_position.item.name
            ),
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "seat",
            GettextLocalizableString.gettext("Seat: Full name"),
            {"seat"},
            lambda seat: (
                FormattingLocalizableString("{seat}", seat=seat) if seat else None
            ),
            GettextLocalizableString.gettext("Ground floor, Row 3, Seat 4"),
            group=GettextLocalizableString.gettext("Seating"),
        ),
        FunctionalWalletTextPlaceholder(
            "seat_zone",
            GettextLocalizableString.gettext("Seat: Zone"),
            {"seat"},
            lambda seat: seat.zone_name,
            GettextLocalizableString.gettext("Ground floor"),
            group=GettextLocalizableString.gettext("Seating"),
        ),
        FunctionalWalletTextPlaceholder(
            "seat_row",
            GettextLocalizableString.gettext("Seat: Row"),
            {"seat"},
            lambda seat: seat.row_label or seat.row_name,
            "C",
            group=GettextLocalizableString.gettext("Seating"),
        ),
        FunctionalWalletTextPlaceholder(
            "seat_number",
            GettextLocalizableString.gettext("Seat: Seat Number"),
            {"seat"},
            lambda seat: seat.seat_label or seat.seat_number,
            "5",
            group=GettextLocalizableString.gettext("Seating"),
        ),
        FunctionalWalletTextPlaceholder(
            "attendee_name",
            GettextLocalizableString.gettext("Attendee name"),
            {"order_position"},
            lambda order_position: order_position.attendee_name,
            group=GettextLocalizableString.gettext("Attendee"),
        ),
        FunctionalWalletTextPlaceholder(
            "program_start",
            GettextLocalizableString.gettext("Programm times: Start"),
            {"item", "subevent_or_event"},
            lambda item, subevent_or_event: (
                LocalizableDatetime(
                    min(pt.start for pt in item.program_times.all()).astimezone(
                        subevent_or_event.timezone
                    ),
                    "SHORT_DATETIME_FORMAT",
                )
                if item.program_times.all()
                else None
            ),
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "program_end",
            GettextLocalizableString.gettext("Programm times: End"),
            {"item", "subevent_or_event"},
            lambda item, subevent_or_event: (
                LocalizableDatetime(
                    max(pt.end for pt in item.program_times.all()).astimezone(
                        subevent_or_event.timezone
                    ),
                    "SHORT_DATETIME_FORMAT",
                )
                if item.program_times.all()
                else None
            ),
            group=GettextLocalizableString.gettext("Product"),
        ),
        FunctionalWalletTextPlaceholder(
            "purchase_date",
            GettextLocalizableString.gettext("Purchase Date"),
            {"order", "subevent_or_event"},
            lambda order, subevent_or_event: LocalizableDatetime(
                order.datetime.astimezone(subevent_or_event.timezone),
                "SHORT_DATETIME_FORMAT",
            ),
            group=GettextLocalizableString.gettext("Order"),
        ),
        FunctionalWalletTextPlaceholder(
            "website",
            GettextLocalizableString.gettext("Website"),
            {"order_position", "order"},
            website,
            group=GettextLocalizableString.gettext("Event"),
        ),
    ]
