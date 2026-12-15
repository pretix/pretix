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
import os.path
import re
from functools import cached_property

from django.core.management.commands import makemessages


def is_valid_locale(locale):
    return re.match(r"^[a-z]+$", locale) or re.match(r"^[a-z]+_[A-Z0-9].*$", locale)


makemessages.is_valid_locale = is_valid_locale


class VueAwareBuildFile(makemessages.BuildFile):
    @cached_property
    def is_templatized(self):
        file_ext = os.path.splitext(self.translatable.file)[1]
        if self.domain == "djangojs" and file_ext == ".vue":
            return True
        return super().is_templatized

    def preprocess(self):
        file_ext = os.path.splitext(self.translatable.file)[1]
        if self.domain == "djangojs" and file_ext == ".vue":
            with open(self.path, encoding="utf-8") as fp:
                src_file = fp.read()

            template_parts = re.findall(r'"([pn]?gettext\(.*?\))"', src_file)

            with open(self.work_path, "w", encoding="utf-8") as fp:
                fp.write('\n'.join([src_file, *template_parts]))

        else:
            super().preprocess()


class Command(makemessages.Command):
    build_file_class = VueAwareBuildFile
