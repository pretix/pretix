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
import collections
import copy
from decimal import Decimal

from django.core.files import File
from django.db import models
from django.db.models.fields import DecimalField
from django.db.models.fields.related_descriptors import (
    ForeignKeyDeferredAttribute, ForwardManyToOneDescriptor,
    ManyToManyDescriptor, ReverseManyToOneDescriptor,
)

from pretix.settings import DEBUG


class Thumbnail(models.Model):
    source = models.CharField(max_length=255)
    size = models.CharField(max_length=255)
    thumb = models.FileField(upload_to='pub/thumbs/', max_length=255)
    created = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        unique_together = (('source', 'size'),)


def modelcopy(obj: models.Model, **kwargs):
    n = obj.__class__(**kwargs)
    for f in obj._meta.fields:
        val = getattr(obj, f.name)
        if isinstance(val, (models.Model, File)):
            setattr(n, f.name, copy.copy(val))
        else:
            setattr(n, f.name, copy.deepcopy(val))
    return n


def copy_objects(qs, to, translate=(), child_relations=(), obj_map=None):
    # Validate arguments
    for rel, kwargs in child_relations:
        assert isinstance(getattr(qs.model, rel), ReverseManyToOneDescriptor)
    for (rel, key, map) in translate:
        assert isinstance(map, collections.abc.Mapping)
        assert isinstance(getattr(qs.model, rel), (ReverseManyToOneDescriptor, ManyToManyDescriptor, ForwardManyToOneDescriptor))

    if obj_map is None:
        obj_map = {}
    for o in qs:
        # Fetch data for child relations
        inst_child_rels = []
        for rel, kwargs in child_relations:
            qs = getattr(o, rel).all()
            bool(qs)  # ensure query set is fetched
            inst_child_rels.append((getattr(o, rel).field, qs, kwargs))

        # Fetch data and apply translation (via mapping dict) for translated relations
        inst_trans_multi_rels = []
        inst_trans_single_rels = []
        for (rel, key, map) in translate:
            if isinstance(getattr(type(o), rel), (ReverseManyToOneDescriptor, ManyToManyDescriptor)):
                inst_trans_multi_rels.append((rel, [map[key] for key in getattr(o, rel).all().values_list(key, flat=True) if map[key] is not None]))
            elif isinstance(getattr(type(o), rel), ForwardManyToOneDescriptor):
                if key == 'id' and isinstance(getattr(type(o), f'{rel}_id'), ForeignKeyDeferredAttribute):
                    value = getattr(o, f'{rel}_id')
                    inst_trans_single_rels.append((rel, map[value] if value is not None else None))
                else:
                    rel_obj = getattr(o, rel)
                    inst_trans_single_rels.append((rel, map[getattr(rel_obj, key)] if rel_obj is not None else None))

        # Clone this object
        obj_map[o.pk] = o
        o.pk = None
        o._prefetched_objects_cache = {}
        if to:
            setattr(o, to[0], to[1])
        for (field_name, rel_obj) in inst_trans_single_rels:
            setattr(o, field_name, rel_obj)
        o.save(force_insert=True)
        if hasattr(o, 'log_action'):
            o.log_action('pretix.object.cloned')

        # Copy objects from child relations
        for (field, children, kwargs) in inst_child_rels:
            copy_objects(children, to=(field.name, o), **kwargs)
        for (rel_name, rel_objs) in inst_trans_multi_rels:
            getattr(o, rel_name).add(*rel_objs)
    return obj_map


# django 5 contains this in django.utils.choices.flatten_choices
def flatten_choices(choices):
    """Flatten choices by removing nested values."""
    for value_or_group, label_or_nested in choices or ():
        if isinstance(label_or_nested, (list, tuple)):
            yield from label_or_nested
        else:
            yield value_or_group, label_or_nested


def _normalize_decimal(d: Decimal) -> Decimal:
    """
    Strips trailing zeros, e.g.

    20.000 → 20
    20.010 → 20.01
    20.100 → 20.1

    But unlike of Decimal.normalize(), 20.000 will not become 2e+1. Very small decimals might still be represented
    in scientific notation when printed.
    """
    normalized = d.normalize()
    sign, digit, exponent = normalized.as_tuple()
    if exponent > 0:
        return normalized.quantize(1)
    return normalized


class NormalizedDecimalField(DecimalField):
    """
    Variant of DecimalField that never outputs the trailing zeros, so we always have normalized decimals internally.
    Use this only for fields where the trailing zeros are pointless (e.g. percentages), not for monetary amounts.
    """

    def from_db_value(self, value, expression, connection):
        if value is not None:
            value = _normalize_decimal(value)
        return value


def get_prefetch_cache(related_manager):
    if hasattr(related_manager, 'get_prefetch_cache'):
        return related_manager.get_prefetch_cache()
    else:
        try:
            return related_manager.instance._prefetched_objects_cache[
                related_manager.field.remote_field.cache_name
            ]
        except (AttributeError, KeyError):
            return None


def is_prefetched(related_manager):
    return get_prefetch_cache(related_manager) is not None


def find_first_with_cache(related_manager, **filter_kwargs):
    if is_prefetched(related_manager):
        for candidate in related_manager.all():
            if _evaluate_simple_filter(candidate, **filter_kwargs):
                return candidate
    else:
        result = related_manager.filter(**filter_kwargs).first()
        if result and DEBUG:
            assert _evaluate_simple_filter(result, **filter_kwargs)  # ensure we only build filters that are compatible with _evaluate_simple_filter
        return result


def filter_with_cache(related_manager, **filter_kwargs):
    qs = related_manager.filter(**filter_kwargs)
    if is_prefetched(related_manager):
        qs._result_cache = [obj for obj in related_manager.all() if _evaluate_simple_filter(obj, **filter_kwargs)]
    return qs


def _evaluate_simple_filter(obj, **filter_kwargs):
    for key, expected_value in filter_kwargs.items():
        path = key.split('__')
        o = obj
        for p in path:
            o = getattr(o, p)
        if o != expected_value:
            return False
    return True


def make_defer_by_default_manager(deferred_fields, parent=models.Manager):
    class DeferByDefaultManager(parent):
        def get_queryset(self):
            return super().get_queryset().defer(**deferred_fields)

    return DeferByDefaultManager
