import json
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import BadRequest
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView, DeleteView, DetailView, ListView, View,
)

from pretix.base.i18n import language
from pretix.base.middleware import add_to_response_csp
from pretix.base.models.orders import OrderPosition
from pretix.base.models.wallet import WalletLayout
from pretix.base.services import tickets
from pretix.base.services.tickets import get_preview_position
from pretix.base.views.tasks import AsyncAction
from pretix.base.wallet import (
    get_available_platforms, get_platform, pass_style_registry,
)
from pretix.base.wallet.placeholders import (
    get_wallet_placeholder_renderer, get_wallet_placeholders,
)
from pretix.base.wallet.tasks import get_pass
from pretix.control.forms.event import WalletLayoutCreateForm
from pretix.control.permissions import EventPermissionRequiredMixin
from pretix.control.views.orders import OrderView
from pretix.helpers.database import rolledback_transaction
from pretix.helpers.i18n import localizable_to_dict
from pretix.helpers.models import modelclone


def get_editor_placeholders(event):
    with (
        rolledback_transaction(),
        language(event.settings.locale, event.settings.region),
    ):
        p = get_preview_position(event)
        context = get_wallet_placeholder_renderer(order_position=p)
        placeholders = {
            t: {
                pid: {
                    "label": (localizable_to_dict(p.label, event.settings.locales)),
                    "sample": str(context.render_sample(p)),
                    "required_context": list(sorted(p.required_context)),
                    "group": p.group
                }
                for pid, p in ps.items()
            }
            for t, ps in get_wallet_placeholders(event).items()
        }
    return placeholders


class WalletLayoutMixin:
    model = WalletLayout
    permission = "event.settings.general:write"
    pk_url_kwarg = "layout"
    context_object_name = "layouts"

    def get_queryset(self):
        return self.request.event.wallet_layouts.all()


class LayoutListView(WalletLayoutMixin, EventPermissionRequiredMixin, ListView):
    template_name = "pretixcontrol/wallet/layout_list.html"


class LayoutDetailView(WalletLayoutMixin, EventPermissionRequiredMixin, DetailView):
    pass


class LayoutEditorView(LayoutDetailView):
    template_name = "pretixcontrol/wallet/edit.html"

    def get_context_data(self, **kwargs) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["platforms"] = [
            {
                "identifier": platform.identifier,
                "name": platform.name,
                "styles": {
                    style.identifier: style(self.request.event).asdict()
                    for style, _meta in pass_style_registry.filter(
                        active_in=self.request.event, platform=platform.identifier
                    )
                },
            }
            for platform in sorted(
                get_available_platforms(self.request.event, show_disabled=True),
                key=lambda x: x.identifier,
            )
        ]
        context["placeholders"] = get_editor_placeholders(self.request.event)
        context["locales"] = {
            l: dict(settings.LANGUAGES).get(l, l)
            for l in self.request.event.settings.get("locales")
        }

        return context

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        add_to_response_csp(
            response,
            {
                "img-src": ["blob:"],
            },
        )
        return response


class LayoutCreateView(WalletLayoutMixin, EventPermissionRequiredMixin, CreateView):
    template_name = "pretixcontrol/wallet/create.html"
    form_class = WalletLayoutCreateForm
    permission = "event.settings.general:write"

    def form_valid(self, form):
        self.object = form.save()
        self.object.log_action(
            action="pretix.plugins.wallet.layout.created",
            user=self.request.user,
            data={
                **form.cleaned_data,
                "copy_from": self.copy_from.pk if self.copy_from else None,
            },
        )
        if self.copy_from:
            for pl in self.copy_from.platform_layouts.all():
                modelclone(pl, parent=self.object).save()
        else:
            for platform in get_available_platforms(
                event=self.request.event, show_disabled=True
            ):
                if not platform.default_style:
                    continue
                style, _meta = pass_style_registry.get(
                    active_in=self.request.event,
                    identifier=(platform.identifier, platform.default_style),
                )
                if not style:
                    continue
                layout = style(self.request.event).default_layout
                self.object.platform_layouts.get_or_create(
                    platform=platform.identifier,
                    defaults={"style": style.identifier, "layout": layout},
                )

        return HttpResponseRedirect(self.get_success_url())

    def get_form_kwargs(self) -> dict[str, Any]:
        kwargs = super().get_form_kwargs()
        kwargs["event"] = self.request.event

        if self.copy_from:
            kwargs["instance"] = modelclone(self.copy_from, default=False)
            kwargs.setdefault("initial", {})

        return kwargs

    def get_success_url(self) -> str:
        return reverse(
            "control:event.wallet.edit",
            kwargs={
                "organizer": self.request.event.organizer.slug,
                "event": self.request.event.slug,
                "layout": self.object.pk,
            },
        )

    @cached_property
    def copy_from(self) -> WalletLayout | None:
        if self.request.GET.get("copy_from"):
            try:
                return self.get_queryset().get(pk=self.request.GET.get("copy_from"))
            except WalletLayout.DoesNotExist:
                pass


class LayoutPreviewView(EventPermissionRequiredMixin, View):
    permission = "event.settings.general:write"

    def post(self, request, **kwargs):
        event = request.event
        platform_id = request.POST.get("platform")
        style_id = request.POST.get("style")
        layout = request.POST.get("layout")
        file_settings = json.loads(request.POST.get("file_settings"))
        base_layout = (
            event.wallet_layouts.get(pk=request.POST.get("id"))
            .platform_layouts.filter(platform=platform_id)
            .first()
        )

        if base_layout:
            base_file_settings = {
                fs.key: fs.file for fs in base_layout.file_settings.all()
            }
        else:
            base_file_settings = {}

        platform = get_platform(event, platform_id, show_disabled=True)
        if not platform:
            raise BadRequest("Unknown platform")

        style, _meta = pass_style_registry.get(
            active_in=event, identifier=(platform_id, style_id)
        )
        if not style:
            raise BadRequest("Unknown style")

        layout = json.loads(layout)
        with (
            rolledback_transaction(),
            language(request.event.settings.locale, request.event.settings.region),
        ):
            p = get_preview_position(request.event)
            l = style(event=event, layout=layout)
            file_settings = {
                **base_file_settings,
                **l.extract_file_settings(request, file_settings),
            }
            layout = style(event, layout, file_settings)
            layout.validate()

            result = platform.generate_preview(p, layout)
            if isinstance(result, str):
                return redirect(result)
            else:
                ext, mimet, data = result
                resp = HttpResponse(
                    data,
                    content_type=mimet,
                    headers={
                        "Content-Disposition": 'attachment; filename="ticket-preview.{}"'.format(
                            ext.lstrip(".")
                        )
                    },
                )
            return resp


class LayoutSetDefault(LayoutDetailView):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if not obj.default:
            for layout in request.event.wallet_layouts.filter(default=True):
                layout.log_action(
                    "pretix.plugins.wallet.layout.changed",
                    user=self.request.user,
                    data={
                        "default": False,
                    },
                )
                layout.default = False
                layout.save(update_fields=["default"])
            obj.log_action(
                "pretix.plugins.wallet.layout.changed",
                user=self.request.user,
                data={
                    "default": True,
                },
            )
            obj.default = True
            obj.save(update_fields=["default"])
            tickets.invalidate_cache.apply_async(
                kwargs={"event": self.request.event.pk, "provider": "wallet"}
            )
        messages.success(self.request, _("Your changes have been saved."))
        return redirect(self.get_success_url())

    def get_success_url(self) -> str:
        return reverse(
            "control:event.wallet.index",
            kwargs={
                "organizer": self.request.event.organizer.slug,
                "event": self.request.event.slug,
            },
        )


class LayoutDelete(WalletLayoutMixin, DeleteView):
    template_name = "pretixcontrol/wallet/delete.html"

    def get_success_url(self) -> str:
        return reverse(
            "control:event.wallet.index",
            kwargs={
                "organizer": self.request.event.organizer.slug,
                "event": self.request.event.slug,
            },
        )

    @transaction.atomic
    def form_valid(self, form):
        self.object = self.get_object()
        if self.object.allow_delete():
            self.object.log_action(
                action="pretix.plugins.wallet.layout.deleted", user=self.request.user
            )
            self.object.delete()
            tickets.invalidate_cache.apply_async(
                kwargs={"event": self.request.event.pk, "provider": "wallet"}
            )
            messages.success(self.request, _("The selected layout been deleted."))
        else:
            messages.error(self.request, _("The selected layout cannot be deleted."))

        return redirect(self.get_success_url())


class OrderDownloadMixin:
    task = get_pass

    def get_success_message(self, value):
        return ""

    def get_success_url(self, value):
        return value

    @cached_property
    def platform(self):
        if platform := self.kwargs.get("platform"):
            return get_platform(self.request.event, platform, show_disabled=True)


class WalletGetView(OrderDownloadMixin, AsyncAction, OrderView):
    permission = "event.orders:read"

    def get_error_url(self):
        return self.get_order_url()

    @cached_property
    def order_position(self):
        try:
            return self.order.positions.get(pk=self.kwargs.get("position"))
        except OrderPosition.DoesNotExist:
            return None

    def post(self, request, *args, **kwargs):
        if not self.platform:
            return self.error(_("You requested an invalid wallet platform."))
        if not self.order_position:
            raise Http404(
                _("Unknown order code or not authorized to access this order.")
            )

        if "position" in kwargs:
            if not self.platform.is_available_for_position(self.order_position):
                return self.error(_("Ticket download is not enabled for this product."))
            return self.do(
                "orderposition", self.order_position.pk, self.platform.identifier, True
            )
        else:
            return self.do("order", self.order.pk, self.platform.identifier, True)
