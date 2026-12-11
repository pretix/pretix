#
# This file is part of pretix (Community Edition).
#
# Copyright (C) 2014-2020  Raphael Michel and contributors
# Copyright (C) 2020-today pretix GmbH and contributors
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General
# Public License as published by the Free Software Foundation in version 3 of the License.
#
# ADDITIONAL TERMS APPLY: Pursuant to Section 7 of the GNU Affero General Public License, additional terms are
# applicable granting you additional permissions and placing additional restrictions on your usage of this software.
# Please refer to the pretix LICENSE file to obtain the full terms applicable to this work. If you did not receive
# this file, see <https://pretix.eu/about/en/license>.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU Affero General Public License for more
# details.
#
# You should have received a copy of the GNU Affero General Public License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.
#
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.utils.timezone import now
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.reverse import reverse

from pretix.api.pagination import TotalOrderingFilter
from pretix.api.serializers.exporters import (
    ExporterSerializer, JobRunSerializer, ScheduledEventExportSerializer,
    ScheduledOrganizerExportSerializer,
)
from pretix.base.exporter import OrganizerLevelExportMixin
from pretix.base.models import (
    CachedFile, Device, ScheduledEventExport, ScheduledOrganizerExport,
    TeamAPIToken,
)
from pretix.base.models.organizer import TeamQuerySet
from pretix.base.services.export import (
    ExportError, export, init_event_exporters, init_organizer_exporters,
    multiexport,
)
from pretix.helpers.celery import get_task_result
from pretix.helpers.http import ChunkBasedFileResponse


class ExportersMixin:
    def list(self, request, *args, **kwargs):
        res = ExporterSerializer(self.exporters, many=True)
        return Response({
            "count": len(self.exporters),
            "next": None,
            "previous": None,
            "results": res.data
        })

    def get_object(self):
        instances = [e for e in self.exporters if e.identifier == self.kwargs.get('pk')]
        if not instances:
            raise Http404()
        return instances[0]

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = ExporterSerializer(instance)
        return Response(serializer.data)

    @action(detail=True, methods=['GET'], url_name='download', url_path='download/(?P<asyncid>[^/]+)/(?P<cfid>[^/]+)')
    def download(self, *args, **kwargs):
        cf = get_object_or_404(CachedFile, id=kwargs['cfid'], web_download=True)
        if not cf.allowed_for_session(self.request, "exporters-api"):
            return Response(
                {'status': 'failed', 'message': 'Unknown file ID or export failed'},
                status=status.HTTP_410_GONE
            )
        if cf.file:
            resp = ChunkBasedFileResponse(cf.file.file, content_type=cf.type)
            resp['Content-Disposition'] = 'attachment; filename="{}"'.format(cf.filename).encode("ascii", "ignore")
            return resp
        elif not settings.HAS_CELERY:
            return Response(
                {'status': 'failed', 'message': 'Unknown file ID or export failed'},
                status=status.HTTP_410_GONE
            )

        res = get_task_result(kwargs['asyncid'], task_name=self.task)
        if res.failed():
            if isinstance(res.info, dict) and res.info['exc_type'] == 'ExportError':
                msg = res.info['exc_message']
            else:
                msg = 'Internal error'
            return Response(
                {'status': 'failed', 'message': msg},
                status=status.HTTP_410_GONE
            )

        return Response(
            {
                'status': 'running' if res.state in ('PROGRESS', 'STARTED', 'SUCCESS') else 'waiting',
                'percentage': res.result.get('value', None) if res.result else None,
            },
            status=status.HTTP_409_CONFLICT
        )

    @action(detail=True, methods=['POST'])
    def run(self, *args, **kwargs):
        instance = self.get_object()
        serializer = JobRunSerializer(exporter=instance, data=self.request.data)
        serializer.is_valid(raise_exception=True)

        cf = CachedFile(web_download=True)
        cf.bind_to_session(self.request, "exporters-api")
        cf.date = now()
        cf.expires = now() + timedelta(hours=24)
        cf.save()
        d = serializer.data
        for k, v in d.items():
            if isinstance(v, set):
                d[k] = list(v)
        async_result = self.do_export(cf, instance, d)

        url_kwargs = {
            'asyncid': str(async_result.id),
            'cfid': str(cf.id),
        }
        url_kwargs.update(self.kwargs)
        return Response({
            'download': reverse('api-v1:exporters-download', kwargs=url_kwargs, request=self.request)
        }, status=status.HTTP_202_ACCEPTED)


class EventExportersViewSet(ExportersMixin, viewsets.ViewSet):
    permission = None
    task = export

    @cached_property
    def exporters(self):
        raw_exporters = list(init_event_exporters(
            event=self.request.event,
            user=self.request.user if self.request.user and self.request.user.is_authenticated else None,
            token=self.request.auth if isinstance(self.request.auth, TeamAPIToken) else None,
            device=self.request.auth if isinstance(self.request.auth, Device) else None,
            request=self.request,
        ))
        exporters = []
        for ex in sorted(raw_exporters, key=lambda ex: str(ex.verbose_name)):
            try:
                ex._serializer = JobRunSerializer(exporter=ex)
                exporters.append(ex)
            except ExportError:
                pass
        return exporters

    def do_export(self, cf, instance, data):
        return export.apply_async(args=(
            self.request.event.id,
        ), kwargs={
            'user': self.request.user.pk if self.request.user and self.request.user.is_authenticated else None,
            'token': self.request.auth.pk if isinstance(self.request.auth, TeamAPIToken) else None,
            'device': self.request.auth.pk if isinstance(self.request.auth, Device) else None,
            'fileid': str(cf.id),
            'provider': instance.identifier,
            'form_data': data,
        })


class OrganizerExportersViewSet(ExportersMixin, viewsets.ViewSet):
    permission = None
    task = multiexport

    @cached_property
    def exporters(self):
        raw_exporters = list(init_organizer_exporters(
            organizer=self.request.organizer,
            user=self.request.user if self.request.user and self.request.user.is_authenticated else None,
            token=self.request.auth if isinstance(self.request.auth, TeamAPIToken) else None,
            device=self.request.auth if isinstance(self.request.auth, Device) else None,
            request=self.request,
        ))
        exporters = []
        for ex in sorted(raw_exporters, key=lambda ex: str(ex.verbose_name)):
            try:
                ex._serializer = JobRunSerializer(exporter=ex)
                exporters.append(ex)
            except ExportError:
                pass
        return exporters

    def do_export(self, cf, instance, data):
        return multiexport.apply_async(kwargs={
            'organizer': self.request.organizer.id,
            'user': self.request.user.id if self.request.user and self.request.user.is_authenticated else None,
            'token': self.request.auth.pk if isinstance(self.request.auth, TeamAPIToken) else None,
            'device': self.request.auth.pk if isinstance(self.request.auth, Device) else None,
            'fileid': str(cf.id),
            'provider': instance.identifier,
            'form_data': data
        })


class ScheduledExportersViewSet(viewsets.ModelViewSet):
    filter_backends = (TotalOrderingFilter,)
    ordering = ('id',)
    ordering_fields = ('id', 'export_identifier', 'schedule_next_run')


class ScheduledEventExportViewSet(ScheduledExportersViewSet):
    serializer_class = ScheduledEventExportSerializer
    queryset = ScheduledEventExport.objects.none()
    permission = None

    def get_queryset(self):
        perm_holder = self.request.auth if isinstance(self.request.auth, (TeamAPIToken, Device)) else self.request.user
        if not perm_holder.has_event_permission(self.request.organizer, self.request.event, 'event.settings.general:write',
                                                request=self.request):
            if self.request.user.is_authenticated:
                qs = self.request.event.scheduled_exports.filter(owner=self.request.user)
            else:
                raise PermissionDenied('Scheduled exports require either permission to change event settings or '
                                       'user-specific API access.')
        else:
            qs = self.request.event.scheduled_exports
        return qs.select_related("owner")

    @transaction.atomic()
    def perform_create(self, serializer):
        if not self.request.user.is_authenticated:
            raise PermissionDenied('Creation of exports requires user-specific API access.')
        serializer.save(event=self.request.event, owner=self.request.user)
        serializer.instance.compute_next_run()
        serializer.instance.save(update_fields=["schedule_next_run"])
        self.request.event.log_action(
            'pretix.event.export.schedule.added',
            user=self.request.user,
            auth=self.request.auth,
            data=self.request.data
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['event'] = self.request.event
        ctx['exporters'] = self.exporters
        return ctx

    @cached_property
    def exporters(self):
        exporters = list(init_event_exporters(
            event=self.request.event,
            user=self.request.user if self.request.user and self.request.user.is_authenticated else None,
            token=self.request.auth if isinstance(self.request.auth, TeamAPIToken) else None,
            device=self.request.auth if isinstance(self.request.auth, Device) else None,
            request=self.request,
        ))
        return {e.identifier: e for e in exporters}

    @transaction.atomic()
    def perform_update(self, serializer):
        if not self.request.user.is_authenticated or self.request.user != serializer.instance.owner:
            # This is to prevent a possible privilege escalation where user A creates a scheduled export and
            # user B has settings permission (= they can see the export configuration), but not enough permission
            # to run the export themselves. Without this check, user B could modify the export and add themselves
            # as a recipient. Thereby, user B would gain access to data they can't have.
            exporter = self.exporters.get(serializer.instance.export_identifier)
            if not exporter:
                raise PermissionDenied("No access to exporter.")
            perm_holder = self.request.auth if isinstance(self.request.auth, (TeamAPIToken, Device)) else self.request.user
            if not perm_holder.has_event_permission(self.request.organizer, self.request.event, exporter.get_required_event_permission()):
                raise PermissionDenied("No permission to edit exports you could not run.")
            # An additional check for the new config, such as on organizer level, is not necessary. Since the event is
            # fixed and the export_identifier is read-only, the update cannot include a meaningful change of permissions.

        serializer.save(event=self.request.event)
        serializer.instance.compute_next_run()
        serializer.instance.error_counter = 0
        serializer.instance.error_last_message = None
        serializer.instance.save(update_fields=["schedule_next_run", "error_counter", "error_last_message"])
        self.request.event.log_action(
            'pretix.event.export.schedule.changed',
            user=self.request.user,
            auth=self.request.auth,
            data=self.request.data
        )

    @transaction.atomic()
    def perform_destroy(self, instance):
        self.request.event.log_action(
            'pretix.event.export.schedule.deleted',
            user=self.request.user,
            auth=self.request.auth,
        )
        super().perform_destroy(instance)


class ScheduledOrganizerExportViewSet(ScheduledExportersViewSet):
    serializer_class = ScheduledOrganizerExportSerializer
    queryset = ScheduledOrganizerExport.objects.none()
    permission = None

    def get_queryset(self):
        perm_holder = self.request.auth if isinstance(self.request.auth, (TeamAPIToken, Device)) else self.request.user
        if not perm_holder.has_organizer_permission(self.request.organizer, 'organizer.settings.general:write',
                                                    request=self.request):
            if self.request.user.is_authenticated:
                qs = self.request.organizer.scheduled_exports.filter(owner=self.request.user)
            else:
                raise PermissionDenied('Scheduled exports require either permission to change organizer settings or '
                                       'user-specific API access.')
        else:
            qs = self.request.organizer.scheduled_exports
        return qs.select_related("owner")

    @transaction.atomic()
    def perform_create(self, serializer):
        if not self.request.user.is_authenticated:
            raise PermissionDenied('Creation of exports requires user-specific API access.')
        serializer.save(organizer=self.request.organizer, owner=self.request.user)
        serializer.instance.compute_next_run()
        serializer.instance.save(update_fields=["schedule_next_run"])
        self.request.organizer.log_action(
            'pretix.organizer.export.schedule.added',
            user=self.request.user,
            auth=self.request.auth,
            data=self.request.data
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['organizer'] = self.request.organizer
        ctx['exporters'] = self.exporters
        return ctx

    @cached_property
    def exporters(self):
        exporters = list(init_organizer_exporters(
            organizer=self.request.organizer,
            user=self.request.user if self.request.user and self.request.user.is_authenticated else None,
            token=self.request.auth if isinstance(self.request.auth, TeamAPIToken) else None,
            device=self.request.auth if isinstance(self.request.auth, Device) else None,
            request=self.request,
        ))
        return {e.identifier: e for e in exporters}

    def _check_permission_for_export(self, identifier, form_data):
        perm_holder = (
            self.request.auth if isinstance(self.request.auth, (Device, TeamAPIToken)) else self.request.user
        )
        exporter = self.exporters.get(identifier)
        if not exporter:
            raise PermissionDenied("No access to exporter.")
        if isinstance(exporter, OrganizerLevelExportMixin):
            if not perm_holder.has_organizer_permission(
                self.request.organizer, exporter.get_required_organizer_permission(), request=self.request,
            ):
                raise PermissionDenied("No permission to edit exports you could not run.")
        else:
            if form_data.get("all_events", False) or form_data.get("events") is None:
                if isinstance(self.request.auth, Device):
                    if not self.request.auth.all_events:
                        raise PermissionDenied("No permission to edit exports you could not run.")
                elif isinstance(self.request.auth, TeamAPIToken):
                    if not self.request.auth.team.all_events:
                        raise PermissionDenied("No permission to edit exports you could not run.")
                elif self.request.user.is_authenticated:
                    if not self.request.user.teams.filter(
                        TeamQuerySet.event_permission_q(exporter.get_required_event_permission()),
                        organizer=self.request.organizer,
                        all_events=True,
                    ).exists():
                        raise PermissionDenied("No permission to edit exports you could not run.")
            else:
                events_selected = form_data.get("events", [])
                events_permission = set(perm_holder.get_events_with_permission(
                    exporter.get_required_event_permission(), request=self.request
                ).values_list("pk", flat=True))
                if not all(e in events_permission for e in events_selected):
                    raise PermissionDenied("No permission to edit exports you could not run.")

    @transaction.atomic()
    def perform_update(self, serializer):
        if not self.request.user.is_authenticated or self.request.user != serializer.instance.owner:
            # This is to prevent a possible privilege escalation where user A creates a scheduled export and
            # user B has settings permission (= they can see the export configuration), but not enough permission
            # to run the export themselves. Without this check, user B could modify the export and add themselves
            # as a recipient. Thereby, user B would gain access to data they can't have.
            self._check_permission_for_export(serializer.instance.export_identifier, serializer.instance.export_form_data)
            # After we checked that the API user can work with the original export, we also need to check that they can
            # work with the changed export, otherwise they could change e.g. from "some events" to "all events" and add
            # themselves as a recipient.
            if serializer.validated_data.get('export_form_data') is not None:
                self._check_permission_for_export(serializer.instance.export_identifier, serializer.validated_data['export_form_data'])

        serializer.save(organizer=self.request.organizer)
        serializer.instance.compute_next_run()
        serializer.instance.error_counter = 0
        serializer.instance.error_last_message = None
        serializer.instance.save(update_fields=["schedule_next_run", "error_counter", "error_last_message"])
        self.request.organizer.log_action(
            'pretix.organizer.export.schedule.changed',
            user=self.request.user,
            auth=self.request.auth,
            data=self.request.data
        )

    @transaction.atomic()
    def perform_destroy(self, instance):
        self.request.organizer.log_action(
            'pretix.organizer.export.schedule.deleted',
            user=self.request.user,
            auth=self.request.auth,
        )
        super().perform_destroy(instance)
