from functools import cached_property
from typing import TYPE_CHECKING, TypedDict

import jsonschema
from django.core.exceptions import ValidationError
from django.core.files import File
from i18nfield.strings import LazyI18nString

from pretix.api.helpers import handle_file_upload
from pretix.base.i18n import MaybeTranslatedString
from pretix.base.models import OrderPosition
from pretix.base.signals import PluginAwareClassRegistry
from pretix.base.wallet.placeholders import (
    WalletPlaceholderRenderer, get_wallet_placeholder_renderer,
    get_wallet_placeholders,
)

from .fieldgroups import (
    FieldEntryType, FieldGroup, FieldGroupDisplay, PlaceholderFieldGroup,
)
from .settings import SettingsField, SettingsFile

if TYPE_CHECKING:
    from ..platform import WalletPlatform


class LayoutContext(TypedDict):
    placeholders: dict[str, dict]
    placeholder_renderer: WalletPlaceholderRenderer
    locales: list[str]


class PassStyle:
    platform: type["WalletPlatform"]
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
            locales=self.event.settings.locales,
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
            locales=self.event.settings.locales,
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


class PassStyleRegistry(PluginAwareClassRegistry[PassStyle]):
    base_class = PassStyle

    def __init__(self):
        super().__init__(
            {
                "identifier": lambda o: (o.platform.identifier, o.identifier),
                "platform": lambda o: o.platform.identifier,
            }
        )
