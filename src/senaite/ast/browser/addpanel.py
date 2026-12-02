# -*- coding: utf-8 -*-
#
# This file is part of SENAITE.AST.
#
# SENAITE.AST is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free
# Software Foundation, version 2.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program; if not, write to the Free Software Foundation, Inc., 51
# Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#
# Copyright 2020-2025 by it's authors.
# Some rights reserved, see README and LICENSE.

from bika.lims import api
from plone.memoize import view
from Products.Five.browser import BrowserView
from senaite.ast import utils
from senaite.ast.calc import allow_empty_categories
from senaite.ast.calc import calc_sensitivity_categories
from senaite.ast.config import BREAKPOINTS_TABLE_KEY
from senaite.ast.config import DISK_CONTENT_KEY
from senaite.ast.config import METHOD_DIFFUSION_DISK_ID
from senaite.ast.config import METHOD_MIC_ID
from senaite.ast.config import MIC_KEY
from senaite.ast.config import REPORT_EXTRAPOLATED_KEY
from senaite.ast.config import REPORT_KEY
from senaite.ast.config import RESISTANCE_KEY
from senaite.ast.config import ZONE_SIZE_KEY
from senaite.ast.utils import get_extrapolated_antibiotics
from senaite.ast.utils import update_breakpoint_tables_choices


class AddPanelView(BrowserView):
    """View that generates the analyses to be assigned to the context based on
     the configuration of the panel uid from the POST
    """

    def __call__(self):
        # Get the panel
        panel_uid = self.request.form.get("panel_uid")
        panel = api.get_object(panel_uid)

        # Get the objects assigned to the panel
        antibiotics = map(api.get_object, panel.antibiotics)
        microorganisms = map(api.get_object, panel.microorganisms)

        # Exclude those not identified in the current sample
        identified = utils.get_identified_microorganisms(self.context)
        microorganisms = filter(lambda m: m in identified, microorganisms)

        # Create an analysis for each microorganism
        add = self.add_ast_analysis
        for microorganism in microorganisms:

            # Create/Update the breakpoints table analysis
            if panel.breakpoints_table:
                self.add_breakpoints_analysis(
                    panel, microorganism, antibiotics
                )

            if panel.method == METHOD_DIFFUSION_DISK_ID:
                # Create/Update the disk content (potency) analysis
                if panel.disk_content:
                    add(DISK_CONTENT_KEY, microorganism, antibiotics)

                # Create/Update the zone size analysis
                if panel.zone_size:
                    self.add_zone_analysis(microorganism, antibiotics)

            elif panel.method == METHOD_MIC_ID:
                # Create/Update the minimum inhibitory concentration analysis
                if panel.mic_value:
                    self.add_mic_analysis(microorganism, antibiotics)

            # Create/Update the sensitivity result analysis
            sensitivity = self.add_ast_analysis(RESISTANCE_KEY, microorganism,
                                                antibiotics)

            # Without a breakpoints table, or without a zone diameter or MIC,
            # there is nothing to infer the sensitivity categories from. No
            # result triggers the calculation then, so empty values must be
            # allowed here for the categories to be set by hand. Otherwise,
            # run the calculation, so that the empty values a panel added
            # before allowed do not stick now that the categories can be
            # inferred
            group = utils.get_ast_group(sensitivity)
            if utils.can_infer_categories(group):
                calc_sensitivity_categories(group[BREAKPOINTS_TABLE_KEY])
            else:
                allow_empty_categories(sensitivity)

            # Create/Update the selective reporting analyses
            if panel.selective_reporting:
                self.add_reporting_analysis(microorganism, antibiotics)

                # If there are extrapolated antibiotics defined, add the
                # analysis for selective reporting of extrapolated
                extra = get_extrapolated_antibiotics(antibiotics, uids=True)
                if extra:
                    add(REPORT_EXTRAPOLATED_KEY, microorganism, antibiotics)

        return "{} objects affected".format(len(panel.microorganisms))

    @view.memoize
    def get_ast_analyses_info(self):
        """Returns a dict of (title, analyses) with the analyses assigned to
        the current sample
        """
        # Get the existing AST analyses from this sample
        analyses = utils.get_ast_analyses(self.context)

        # Do a mapping title:analysis
        existing = map(api.get_title, analyses)
        return dict(zip(existing, analyses))

    def get_analysis(self, title):
        """Search for an existing and valid AST-like analysis in current sample
        """
        existing = self.get_ast_analyses_info()
        return existing.get(title)

    def add_ast_analysis(self, keyword, microorganism, antibiotics):
        """Updates or creates an ast analysis for the microorganism and
        antibiotics passed-in
        """
        title = utils.get_analysis_title(keyword, microorganism)
        analysis = self.get_analysis(title)
        if analysis:
            # Add new antibiotics to this analysis
            utils.update_ast_analysis(analysis, antibiotics)
            return analysis

        # Create a new analysis
        sample = self.context
        return utils.create_ast_analysis(sample, keyword, microorganism,
                                         antibiotics)

    def add_breakpoints_analysis(self, panel, microorganism, antibiotics):
        """Updates or creates an analysis for the selection of the clinical
        breakpoints table to use for the automatic calculation of the
        sensitivity testing category (I/R/S) based on the zone diameter (mm)
        submitted by the user
        """
        # Create/update the analysis
        analysis = self.add_ast_analysis(BREAKPOINTS_TABLE_KEY, microorganism,
                                         antibiotics)

        # Get the panel's default breakpoints table
        default_table = None
        if panel.breakpoints_table:
            default_table = panel.breakpoints_table[0]

        # Update each microorganism-antibiotic with suitable breakpoints table
        update_breakpoint_tables_choices(analysis, default_table=default_table)
        return analysis

    def add_mic_analysis(self, microorganism, antibiotics):
        """Updates or creates an analysis for the selection of the Minimum
        Inhibitory Concentration (MIC) value, that allows the introduction of
        '<', '>', '>=' and '<=' operators
        """
        mic = self.add_ast_analysis(MIC_KEY, microorganism, antibiotics)
        interim_fields = mic.getInterimFields()
        for interim_field in interim_fields:
            interim_field["result_type"] = "fraction"
        mic.setInterimFields(interim_fields)
        return mic

    def add_zone_analysis(self, microorganism, antibiotics):
        """Updates or creates an analysis for the capture of the zone size (mm)
        when the method Diffusion Disk is used, that allows the introduction of
        '<', '>', '>=' and '<=' operators
        """
        zone = self.add_ast_analysis(ZONE_SIZE_KEY, microorganism, antibiotics)
        interim_fields = zone.getInterimFields()
        for interim_field in interim_fields:
            interim_field["result_type"] = "fraction"
        zone.setInterimFields(interim_fields)
        return zone

    def add_reporting_analysis(self, microorganism, antibiotics):
        """Creates or updates the selective reporting flag (Y/N) analysis, that
        allows users to specify whether the result for the sensitivity category
        should appear in the final results report
        """
        # add or update the analysis
        an = self.add_ast_analysis(REPORT_KEY, microorganism, antibiotics)
        # result is made of choices (0:|1:Y|2:N), set "Y" as default
        interim_fields = an.getInterimFields()
        for interim_field in interim_fields:
            interim_field["value"] = "1"
        an.setInterimFields(interim_fields)
        return an
