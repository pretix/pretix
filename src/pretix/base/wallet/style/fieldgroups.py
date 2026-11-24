
import enum
from typing import TYPE_CHECKING, Any

from pretix.base.i18n import MaybeTranslatedString
from pretix.base.wallet.placeholders import get_available_context
from pretix.helpers.i18n import localizable_to_dict

if TYPE_CHECKING:
    from . import LayoutContext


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
        context: "LayoutContext",
    ) -> dict:
        raise NotImplementedError()

    def asdict(
        self,
        context: "LayoutContext",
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
        context: "LayoutContext",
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
        context: "LayoutContext",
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
        context: "LayoutContext",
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
