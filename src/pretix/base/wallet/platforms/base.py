import enum
from functools import cached_property
from typing import Any, Iterable, TypedDict

import jsonschema
from django.core.exceptions import ValidationError
from django.core.files import File
from django.utils.functional import classproperty
from django.utils.html import format_html
from django.utils.translation import gettext as _
from i18nfield.strings import LazyI18nString

from pretix.api.helpers import handle_file_upload
from pretix.base.i18n import MaybeTranslatedString
from pretix.base.models import OrderPosition
from pretix.base.models.event import Event
from pretix.base.models.orders import Order
from pretix.base.models.wallet import WalletLayout, WalletPlatformLayout
from pretix.base.settings import SettingsSandbox
from pretix.base.signals import PluginAwareRegistry, is_app_active
from pretix.base.wallet.placeholders import (
    WalletPlaceholderRenderer, get_available_context,
    get_wallet_placeholder_renderer, get_wallet_placeholders,
)
from pretix.helpers.i18n import localizable_to_dict

from .settings import SettingsField, SettingsFile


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


class LayoutContext(TypedDict):
    placeholders: dict[str, dict]
    placeholder_renderer: WalletPlaceholderRenderer
    locales: list[str]


class FieldGroupType(enum.Enum):
    PLACEHOLDER = "placeholder"
    PREDEFINED = "predefined"


class FieldGroupDisplay(enum.Enum):
    PLAIN = "plain"
    WITH_LABEL = "with_label"


class FieldGroup:
    type: FieldGroupType
    identifier: str
    name: str
    description: str
    required: bool = False

    def __init__(self, identifier: str, name: str, description=None, required=False):
        self.identifier = identifier
        self.name = name
        self.required = required
        self.description = description or ""

    def layout_schema(
        self,
        remaining_fields: list["FieldGroup"],
        context: LayoutContext,
    ) -> dict:
        raise NotImplementedError()

    def asdict(
        self,
        context: LayoutContext,
        remaining_fields: list["FieldGroup"],
    ):
        return {
            "type": self.type.value,
            "identifier": self.identifier,
            "name": self.name,
            "description": self.description,
            "required": self.required,
        }

    def default(self, locales: list[str]) -> dict[str, Any]:
        raise NotImplementedError()


class FieldContentType(enum.Enum):
    IMAGE = "image"
    TEXT = "text"


class FieldEntryType(enum.Enum):
    CUSTOM = "custom"
    PLACEHOLDER = "placeholder"


class FieldEntry[T]:
    type: FieldEntryType
    label: MaybeTranslatedString | None
    content: T

    def __init__(
        self,
        type: FieldEntryType,
        content: T,
        label: MaybeTranslatedString | None = None,
    ):
        self.type = type
        self.label = label
        self.content = content

    def asdict(self, locales: list[str]) -> dict:
        return {
            "type": self.type.value,
            "content": self.content,
            "label": (
                localizable_to_dict(self.label, locales)
                if self.label is not None
                else None
            ),
        }


class PlaceholderFieldEntry(FieldEntry[str]):
    type = FieldEntryType.PLACEHOLDER
    content: str

    def __init__(self, content: str, label: MaybeTranslatedString | None = None):
        self.label = label
        self.content = content


class CustomFieldEntry(FieldEntry[MaybeTranslatedString]):
    type: FieldEntryType
    content: MaybeTranslatedString

    def asdict(self, locales: list[str]) -> dict:
        return {
            "type": self.type.value,
            "content": localizable_to_dict(self.content, locales),
            "label": localizable_to_dict(self.label, locales) if self.label else None,
        }


class PredefinedFieldGroup(FieldGroup):
    type = FieldGroupType.PREDEFINED
    default_active: bool

    def __init__(
        self,
        identifier: str,
        name: str,
        description=None,
        required=False,
        default_active=True,
    ):
        self.identifier = identifier
        self.name = name
        self.required = required
        self.description = description or ""
        self.default_active = default_active

    def layout_schema(
        self,
        remaining_fields: list["FieldGroup"],
        context: LayoutContext,
    ):
        return {"type": "object", "properties": {"active": {"type": "boolean"}}}

    def asdict(self, *args, **kwargs):
        return {
            **super().asdict(*args, **kwargs),
            "default_active": self.default_active,
        }

    def default(self, locales):
        return {"active": self.default_active}


class PlaceholderFieldGroup(FieldGroup):
    type = FieldGroupType.PLACEHOLDER
    content_type: FieldContentType
    default_entries: list[FieldEntry]
    display: FieldGroupDisplay
    min_entries: int | None
    max_entries: int | None
    context_args: set[
        str
    ]  # what context arguments are available when rendering this fieldgroup
    can_overflow: bool
    default_overflow: str | None

    def __init__(
        self,
        identifier: str,
        name: str,
        content_type: FieldContentType,
        description: str = "",
        required=False,
        default_entries=None,
        min_entries=None,
        max_entries=None,
        display=FieldGroupDisplay.WITH_LABEL,
        context_args: set[str] | None = None,
        can_overflow: bool = True,
        default_overflow: str | None = None,
    ):
        super().__init__(identifier, name, description, required)
        self.content_type = content_type
        self.default_entries = default_entries or []
        self.min_entries = min_entries
        self.max_entries = max_entries
        self.display = display
        self.context_args = context_args or set()
        self.can_overflow = can_overflow
        self.default_overflow = default_overflow

        if self.required and (self.min_entries is None or self.min_entries < 1):
            self.min_entries = 1

    def asdict(
        self,
        context: LayoutContext,
        remaining_fields: list[FieldGroup],
    ):
        return {
            **super().asdict(context, remaining_fields),
            "content_type": self.content_type.value,
            "default_entries": [x.asdict(context['locales']) for x in self.default_entries],
            "display": self.display.value,
            "min_entries": self.min_entries,
            "max_entries": self.max_entries,
            "context_args": list(
                get_available_context(
                    self.context_args, context["placeholder_renderer"].transformations
                )
            ),
            "overflows": self.overflows(
                remaining_fields, context, self.available_placeholders(context)
            ),
            "default_overflow": self.default_overflow,
        }

    def default(self, locales):
        return {"entries": [x.asdict(locales) for x in self.default_entries]}

    def available_placeholders(self, context):
        content_type_placeholders = (
            context["placeholders"].get(self.content_type.value, {}).values()
        )
        renderer = context["placeholder_renderer"]
        available_placeholders = [
            x.identifier
            for x in content_type_placeholders
            if renderer.is_available(x, self.context_args)
        ]
        return available_placeholders

    def overflows(self, remaining_fields, context, available_placeholders):
        if self.can_overflow:
            return [
                f.identifier
                for f in remaining_fields
                if isinstance(f, PlaceholderFieldGroup)
                and f.content_type == self.content_type
                and f.display == self.display
                and set(available_placeholders)
                <= set(f.available_placeholders(context))
            ]
        else:
            return []

    def layout_schema(
        self,
        remaining_fields: list["FieldGroup"],
        context: LayoutContext,
    ):
        available_placeholders = self.available_placeholders(context)

        return {
            "type": "object",
            "properties": {
                "entries": self.entries_schema(placeholders=available_placeholders),
                "overflow": {
                    "anyOf": [
                        {"type": "null"},
                        {
                            "type": "string",
                            "enum": self.overflows(
                                remaining_fields, context, available_placeholders
                            ),
                        },
                    ]
                },
            },
            "required": ["entries"],
        }

    def entries_schema(self, placeholders: list[str]):
        baseprops = {}
        if self.display == FieldGroupDisplay.WITH_LABEL:
            baseprops["label"] = {"$ref": "#/$defs/I18nString"}

        schema = {
            "type": "array",
            "items": {
                "type": "object",
                "anyOf": [
                    {
                        "properties": {
                            **baseprops,
                            "type": {"const": "placeholder"},
                            "content": {"enum": placeholders},
                        }
                    },
                    {
                        "properties": {
                            **baseprops,
                            "type": {"const": "custom"},
                            "content": {"$ref": "#/$defs/I18nString"},
                        }
                    },
                ],
                "required": ["type", "content"],
            },
        }
        if self.display == FieldGroupDisplay.WITH_LABEL:
            schema["items"]["required"].append("label")
        if self.min_entries is not None:
            schema["minItems"] = self.min_entries
        # max_entries is not enforced here, as the layout can have more fields than that (null-fields are removed, rest is overspilled)
        return schema


class TextFieldGroup(PlaceholderFieldGroup):
    content_type = FieldContentType.TEXT

    def __init__(self, **kwargs):
        super().__init__(content_type=self.content_type, **kwargs)


class ImageFieldGroup(PlaceholderFieldGroup):
    content_type = FieldContentType.IMAGE
    display = FieldGroupDisplay.PLAIN

    def __init__(self, **kwargs):
        super().__init__(content_type=self.content_type, display=self.display, **kwargs)


class PassStyle:
    platform: type[WalletPlatform]
    identifier: str  # unique within platform
    name: str

    def __init__(
        self, event, layout=None, file_settings: dict[str, File] | None = None
    ):
        self.event = event
        self.layout = layout
        self.file_settings = file_settings or {}
        self.placeholders = get_wallet_placeholders(self.event)

    @property
    def fieldgroups(self) -> list[FieldGroup]:
        # order here limits in what order users can configure field "overspilling" (if too many fields are defined, where should the rest go)
        #   -> can only go down in the list
        # we evaluate the fields in this order, so they overspill in this order as well
        return []

    @property
    def settings(self) -> list[SettingsField]:
        return []

    @cached_property
    def _settings_dict(self):
        return {x.identifier: x for x in self.settings}

    @property
    def preview_renderer(self) -> str | None:
        return None

    @property
    def preview_data(self) -> dict:
        return {}

    @property
    def default_layout(self) -> dict:
        return {
            "fieldgroups": {
                fieldgroup.identifier: fieldgroup.default(self.event.settings.locales)
                for fieldgroup in self.fieldgroups
            },
        }

    def get_cleaned_setting(
        self, setting_identifier: str
    ) -> SettingsFile | str | float | bool | None:
        if not self.layout:
            raise ValueError("`layout` needs to be set")

        setting = self._settings_dict.get(setting_identifier)

        if not setting:
            return None

        if setting.type == "image":
            val = self.file_settings.get(setting.identifier)
        else:
            val = self.layout.get("settings", {}).get(
                setting.identifier, setting.default
            )

        return setting.clean(val)

    def asdict(self):
        context = LayoutContext(
            placeholders=self.placeholders,
            placeholder_renderer=get_wallet_placeholder_renderer(),
            locales=self.event.settings.locales
        )
        return {
            "identifier": self.identifier,
            "name": self.name,
            "fieldgroups": [
                x.asdict(
                    context,
                    remaining_fields=self.fieldgroups[i:],
                )
                for i, x in enumerate(self.fieldgroups, 1)
            ],
            "preview_renderer": self.preview_renderer,
            "preview_data": self.preview_data,
            "settings": [x.asdict(self.event.settings.locales) for x in self.settings],
        }

    def layout_schema(self):
        context = LayoutContext(
            placeholders=self.placeholders,
            placeholder_renderer=get_wallet_placeholder_renderer(),
            locales=self.event.settings.locales
        )
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            # TODO: $id
            "title": self.name,
            "type": "object",
            "properties": {
                "fieldgroups": {
                    "description": "Layout Field Groups",
                    "type": "object",
                    "properties": {
                        group.identifier: group.layout_schema(
                            context=context, remaining_fields=self.fieldgroups[i:]
                        )
                        for (i, group) in enumerate(self.fieldgroups, 1)
                    },
                    "required": [
                        group.identifier for group in self.fieldgroups if group.required
                    ],
                },
                "settings": {
                    "type": "object",
                    "properties": {
                        setting.identifier: setting.layout_schema()
                        for setting in self.settings
                        if setting.layout_schema()
                    },
                    "required": [
                        setting.identifier
                        for setting in self.settings
                        if setting.required and setting.layout_schema()
                    ],
                },
            },
            "$defs": {
                "I18nString": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "object", "additionalProperties": {"type": "string"}},
                    ]
                }
            },
        }
        if any(group.required for group in self.fieldgroups):
            schema.setdefault("required", [])
            schema["required"].append("fieldgroups")
        if any(
            setting.required and setting.type == "text" for setting in self.settings
        ):
            schema.setdefault("required", [])
            schema["required"].append("settings")

        return schema

    def render_placeholder(self, context, content_type, content):
        placeholder = self.placeholders.get(content_type, {}).get(content)
        if placeholder:
            placeholder_value = context.render_placeholder(placeholder)
            if placeholder_value:
                return placeholder.label, placeholder_value

        return None, None

    def validate(self):
        schema = self.layout_schema()
        try:
            jsonschema.validate(self.layout, schema)
        except jsonschema.ValidationError as e:
            raise ValidationError("Invalid layout: {}".format(str(e)))

    def extract_file_settings(self, request, file_settings):
        res = {}
        for setting in self.settings:
            if setting.type == "image":
                if file_settings.get(setting.identifier) == "file:keep":
                    res[setting.identifier] = "keep"
                elif data := file_settings.get(setting.identifier):
                    res[setting.identifier] = handle_file_upload(
                        data,
                        request.user,
                        getattr(request, "auth", None),
                        {"image/png", "image/jpeg"},
                    )

        return res

    def _render_placeholder_fieldgroup_entries(self, group, context):
        if not self.layout:
            raise ValueError("`layout` needs to be set")

        group_fields = []
        if group.identifier not in self.layout["fieldgroups"]:
            return group_fields

        for field in self.layout["fieldgroups"][group.identifier]["entries"]:
            field_entry: dict[str, MaybeTranslatedString | None] = {}
            if group.display == FieldGroupDisplay.WITH_LABEL:
                field_entry["label"] = LazyI18nString(field["label"])
            if field["type"] == FieldEntryType.PLACEHOLDER.value:
                label, field_entry["value"] = self.render_placeholder(
                    context, group.content_type.value, field["content"]
                )
                if (
                    group.display == FieldGroupDisplay.WITH_LABEL
                    and not str(field_entry["label"])
                    and label
                ):
                    field_entry["label"] = label

            elif field["type"] == FieldEntryType.CUSTOM.value:
                field_entry["value"] = LazyI18nString(field["content"])
            if "value" in field_entry and field_entry["value"]:
                group_fields.append(field_entry)

        return group_fields

    def get_pass_fields(self, op: OrderPosition):
        if not self.layout:
            raise ValueError("`layout` needs to be set")

        context = get_wallet_placeholder_renderer(event=self.event, order_position=op)

        fields = {}
        for group in self.fieldgroups:
            if not isinstance(group, PlaceholderFieldGroup):
                continue

            fields.setdefault(group.identifier, [])
            fields[group.identifier] += self._render_placeholder_fieldgroup_entries(
                group, context
            )
            if group.min_entries and len(fields[group.identifier]) < group.min_entries:
                raise ValueError(
                    f"Group {group.identifier} needs at least {group.min_entries} entries, but only {len(fields[group.identifier])} were provided"
                )

            if (
                overflow_group := self.layout["fieldgroups"]
                .get(group.identifier, {})
                .get("overflow")
            ):
                fields.setdefault(overflow_group, [])
                fields[overflow_group] += fields[group.identifier][group.max_entries:]
            fields[group.identifier] = fields[group.identifier][: group.max_entries]

        return fields

    def group_is_active(self, identifier: str):
        if not self.layout:
            raise ValueError("`layout` needs to be set")

        return self.layout["fieldgroups"].get(identifier, {}).get("active", False)

    def generate(self, op: OrderPosition):
        raise NotImplementedError()


class PluginAwareClassRegistry[T](PluginAwareRegistry):
    base_class: type[T]

    def register(self, *objs):
        for obj in objs:
            if not issubclass(obj, self.base_class):
                raise TypeError(f"Entries must be derived from {self.base_class}")

        return super().register(*objs)

    def filter(
        self, *, active_in=None, **kwargs
    ) -> Iterable[tuple[type[T], dict[str, Any]]]:
        result = super().filter(**kwargs)
        if active_in is not None:
            result = (
                (entry, meta)
                for entry, meta in result
                if is_app_active(active_in, meta["plugin"])
            )
        return result

    def get(
        self, active_in=None, **kwargs
    ) -> tuple[type[T], dict[str, Any]] | tuple[None, None]:
        return super().get(active_in=active_in, **kwargs)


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


class PassStyleRegistry(PluginAwareClassRegistry[PassStyle]):
    base_class = PassStyle

    def __init__(self):
        super().__init__(
            {
                "identifier": lambda o: (o.platform.identifier, o.identifier),
                "platform": lambda o: o.platform.identifier,
            }
        )
