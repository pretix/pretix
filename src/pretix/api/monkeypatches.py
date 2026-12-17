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
import datetime

from django.db import models
from rest_framework import serializers
from rest_framework.exceptions import ValidationError


class CustomDateField(serializers.DateField):
    def to_internal_value(self, value):
        val = super().to_internal_value(value)
        if val < datetime.date(1900, 1, 1):
            raise ValidationError("Do not pass dates before 1900-01-01")
        return val


class CustomDateTimeField(serializers.DateTimeField):
    def to_internal_value(self, value):
        val = super().to_internal_value(value)
        if val < datetime.datetime(1900, 1, 1, tzinfo=datetime.timezone.utc):
            raise ValidationError("Do not pass dates before 1900-01-01")
        return val


serializers.ModelSerializer.serializer_field_mapping.update({
    models.DateField: CustomDateField,
    models.DateTimeField: CustomDateTimeField,
})
