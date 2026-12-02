Submission of AST analyses without a breakpoint
-----------------------------------------------

The sensitivity category (S/I/R) of an antibiotic is inferred from the
breakpoint defined for the microorganism the analysis is associated to. When
the antibiotic has no breakpoint for that microorganism no category can be
inferred, and the analysis has to remain submittable nonetheless.

Running this test from the buildout directory:

    bin/test test_textual_doctests -t ASTNoBreakpoint


Test Setup
..........

Needed Imports:

    >>> from bika.lims import api
    >>> from bika.lims.api.analysis import is_result_complete
    >>> from bika.lims.utils.analysisrequest import create_analysisrequest
    >>> from bika.lims.workflow import doActionFor as do_action_for
    >>> from bika.lims.workflow import isTransitionAllowed
    >>> from DateTime import DateTime
    >>> from plone.app.testing import setRoles
    >>> from plone.app.testing import TEST_USER_ID
    >>> from senaite.ast.browser.addpanel import AddPanelView
    >>> from senaite.ast.config import BREAKPOINTS_TABLE_KEY
    >>> from senaite.ast.config import IDENTIFICATION_KEY
    >>> from senaite.ast.config import METHOD_DIFFUSION_DISK_ID
    >>> from senaite.ast.config import METHOD_MIC_ID
    >>> from senaite.ast.config import MIC_KEY
    >>> from senaite.ast.config import RESISTANCE_KEY
    >>> from senaite.ast.config import ZONE_SIZE_KEY
    >>> from senaite.ast.utils import create_ast_analyses
    >>> from senaite.ast.utils import get_ast_group
    >>> from senaite.ast.utils import get_service
    >>> from senaite.ast.utils import get_sensitivity_category_value
    >>> from zope.annotation.interfaces import IAnnotations

Variables:

    >>> portal = self.portal
    >>> request = self.request
    >>> bika_setup = portal.bika_setup
    >>> date_now = DateTime().strftime("%Y-%m-%d")

Functional Helpers:

    >>> def new_sample(services):
    ...     values = {
    ...         "Client": client.UID(),
    ...         "Contact": contact.UID(),
    ...         "DateSampled": date_now,
    ...         "SampleType": sampletype.UID()}
    ...     service_uids = map(api.get_uid, services)
    ...     sample = create_analysisrequest(client, request, values, service_uids)
    ...     transitioned = do_action_for(sample, "receive")
    ...     return sample

    >>> def get_interim(analysis, keyword):
    ...     interims = analysis.getInterimFields()
    ...     interims = filter(lambda i: i["keyword"] == keyword, interims)
    ...     return interims[0] if interims else None

    >>> def set_zone_sizes(analysis, size):
    ...     interims = analysis.getInterimFields()
    ...     for interim in interims:
    ...         interim["value"] = size
    ...     analysis.setInterimFields(interims)

We need to create some basic objects for the test:

    >>> setRoles(portal, TEST_USER_ID, ["LabManager"])
    >>> client = api.create(portal.clients, "Client", Name="Happy Hills", ClientID="HH")
    >>> contact = api.create(client, "Contact", Firstname="Rita", Lastname="Mohale")
    >>> sampletype = api.create(portal.setup.sampletypes, "SampleType", title="Blood", Prefix="BL")
    >>> labcontact = api.create(bika_setup.bika_labcontacts, "LabContact", Firstname="Lab", Lastname="Manager")
    >>> department = api.create(portal.setup.departments, "Department", title="Microbiology", Manager=labcontact)
    >>> category = api.create(portal.setup.analysiscategories, "AnalysisCategory", title="Microbiology", Department=department)
    >>> gram = api.create(bika_setup.bika_analysisservices, "AnalysisService", title="GRAM", Keyword="GRAM", Category=category.UID())

Create a microorganism and two antibiotics, and a breakpoints table with a
breakpoint for the first antibiotic only:

    >>> ecoli = api.create(bika_setup.microorganisms, "Microorganism", title="Escherichia coli")
    >>> amx = api.create(bika_setup.antibiotics, "Antibiotic", title="Amoxicillin", abbreviation="AMX")
    >>> cip = api.create(bika_setup.antibiotics, "Antibiotic", title="Ciprofloxacin", abbreviation="CIP")
    >>> bp_table = api.create(bika_setup.astbreakpoints, "BreakpointsTable", title="EUCAST")
    >>> bp_table.breakpoints = [
    ...     {"antibiotic": api.get_uid(amx),
    ...      "microorganism": api.get_uid(ecoli),
    ...      "diameter_s": 14, "diameter_r": 14,
    ...      "disk_content": 10,
    ...      "mic_s": 0.0, "mic_r": 0.0},
    ... ]


Antibiotic without a breakpoint for the microorganism
.....................................................

Create the AST analyses for both antibiotics:

    >>> sample = new_sample([gram])
    >>> keywords = [ZONE_SIZE_KEY, BREAKPOINTS_TABLE_KEY, RESISTANCE_KEY]
    >>> ast_analyses = create_ast_analyses(sample, keywords, ecoli, [amx, cip])
    >>> group = get_ast_group(ast_analyses[0])

Only one breakpoints table suits the first antibiotic, while for the second
one the only choice available is `N/S` (not selected), stored as `0`:

    >>> breakpoints = group[BREAKPOINTS_TABLE_KEY]
    >>> get_interim(breakpoints, "AMX").get("choices") == "0:N/S|{}:EUCAST".format(api.get_uid(bp_table))
    True

    >>> get_interim(breakpoints, "CIP").get("choices")
    '0:N/S'

    >>> get_interim(breakpoints, "CIP").get("value")
    '0'

Select the breakpoints table for the antibiotic that has one:

    >>> interims = breakpoints.getInterimFields()
    >>> for interim in interims:
    ...     if interim["keyword"] == "AMX":
    ...         interim["value"] = api.get_uid(bp_table)
    >>> breakpoints.setInterimFields(interims)

Enter the zone diameters for both antibiotics and run the calculation:

    >>> zone = group[ZONE_SIZE_KEY]
    >>> set_zone_sizes(zone, "20")
    >>> zone.calculateResult(override=True)
    True

A sensitivity category is inferred for the antibiotic with a breakpoint, and
its result variable does not allow empty values:

    >>> sensitivity = group[RESISTANCE_KEY]
    >>> get_interim(sensitivity, "AMX").get("value")
    '1'

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    False

No category can be inferred for the antibiotic without a breakpoint, so the
choice with no category (`0`) is assigned and empty values are allowed:

    >>> get_interim(sensitivity, "CIP").get("value")
    '0'

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

Therefore the analysis can be submitted:

    >>> is_result_complete(sensitivity)
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    True

    >>> transitioned = do_action_for(sensitivity, "submit")
    >>> api.get_workflow_status_of(sensitivity)
    'to_be_verified'

And so can the analyses for the zone diameters and the breakpoints tables:

    >>> transitioned = do_action_for(breakpoints, "submit")
    >>> api.get_workflow_status_of(breakpoints)
    'to_be_verified'

    >>> transitioned = do_action_for(zone, "submit")
    >>> api.get_workflow_status_of(zone)
    'to_be_verified'


No sensitivity category for any of the antibiotics
..................................................

The result of the sensitivity category analysis is a list with the categories
to report, that is empty when no category could be inferred at all. An empty
list is an empty result, so the "nothing to report" result is stored instead
and the analysis remains submittable:

    >>> sample = new_sample([gram])
    >>> ast_analyses = create_ast_analyses(sample, keywords, ecoli, [cip])
    >>> group = get_ast_group(ast_analyses[0])
    >>> zone = group[ZONE_SIZE_KEY]
    >>> set_zone_sizes(zone, "20")
    >>> zone.calculateResult(override=True)
    True

    >>> sensitivity = group[RESISTANCE_KEY]
    >>> get_interim(sensitivity, "CIP").get("value")
    '0'

    >>> sensitivity.getResult()
    '-'

    >>> is_result_complete(sensitivity)
    True

    >>> transitioned = do_action_for(sensitivity, "submit")
    >>> api.get_workflow_status_of(sensitivity)
    'to_be_verified'


A missing zone diameter is still required
.........................................

Empty values are only allowed for the sensitivity category, and only because
no breakpoint is available. As long as no zone diameter is entered, no
category is assigned and the analysis cannot be submitted:

    >>> sample = new_sample([gram])
    >>> ast_analyses = create_ast_analyses(sample, keywords, ecoli, [cip])
    >>> group = get_ast_group(ast_analyses[0])
    >>> sensitivity = group[RESISTANCE_KEY]
    >>> get_interim(sensitivity, "CIP").get("value")
    ''

    >>> get_interim(sensitivity, "CIP").get("allow_empty")

    >>> isTransitionAllowed(sensitivity, "submit")
    False

    >>> zone = group[ZONE_SIZE_KEY]
    >>> isTransitionAllowed(zone, "submit")
    False


No breakpoints table analysis at all
....................................

A panel can be configured without a default breakpoints table, and then no
analysis for the selection of a breakpoints table is created along with the
others. There is nothing to infer a sensitivity category from in that case
either, so the categories are set by hand and empty values are allowed:

    >>> sample = new_sample([gram])
    >>> no_bp_keywords = [ZONE_SIZE_KEY, RESISTANCE_KEY]
    >>> ast_analyses = create_ast_analyses(
    ...     sample, no_bp_keywords, ecoli, [amx, cip])
    >>> group = get_ast_group(ast_analyses[0])
    >>> BREAKPOINTS_TABLE_KEY in group
    False

Enter the zone diameters for both antibiotics and run the calculation:

    >>> zone = group[ZONE_SIZE_KEY]
    >>> set_zone_sizes(zone, "20")
    >>> zone.calculateResult(override=True)
    True

Amoxicillin has a breakpoint in the table created above, but there is no
analysis to select that table with. No category is inferred for either
antibiotic then, and both allow empty values:

    >>> sensitivity = group[RESISTANCE_KEY]
    >>> get_interim(sensitivity, "AMX").get("value")
    ''

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

Therefore the analysis can be submitted:

    >>> isTransitionAllowed(sensitivity, "submit")
    True

And a category the user sets by hand is kept when results are saved again:

    >>> interims = sensitivity.getInterimFields()
    >>> for interim in interims:
    ...     if interim["keyword"] == "AMX":
    ...         interim["value"] = get_sensitivity_category_value("S")
    >>> sensitivity.setInterimFields(interims)
    >>> zone.calculateResult(override=True)
    True

    >>> cat = get_interim(sensitivity, "AMX").get("value")
    >>> cat == get_sensitivity_category_value("S")
    True


No zone diameter nor MIC analysis
.................................

The other way round, a breakpoints table can be selected for the antibiotics
while no zone diameter or MIC is captured. The calculation runs when the
selection is saved, but there is no value to infer a category from, so the
empty values are allowed:

    >>> sample = new_sample([gram])
    >>> no_target_keywords = [BREAKPOINTS_TABLE_KEY, RESISTANCE_KEY]
    >>> ast_analyses = create_ast_analyses(
    ...     sample, no_target_keywords, ecoli, [amx, cip])
    >>> group = get_ast_group(ast_analyses[0])
    >>> ZONE_SIZE_KEY in group or MIC_KEY in group
    False

    >>> sensitivity = group[RESISTANCE_KEY]
    >>> get_interim(sensitivity, "AMX").get("allow_empty")

Select the breakpoints table for the antibiotic that has one and save it:

    >>> breakpoints = group[BREAKPOINTS_TABLE_KEY]
    >>> interims = breakpoints.getInterimFields()
    >>> for interim in interims:
    ...     if interim["keyword"] == "AMX":
    ...         interim["value"] = api.get_uid(bp_table)
    >>> breakpoints.setInterimFields(interims)
    >>> breakpoints.calculateResult(override=True)
    True

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    True


Analyses added through a panel
..............................

The calculation only runs when the result of the breakpoints table, the zone
diameter or the MIC analysis is saved. When the panel does not create the
analyses needed to infer a category, the empty values have to be allowed
when the analyses are added, or nothing would ever allow them.

Create a sample with the microorganism identified, ready for the AST panels
to be added:

    >>> def new_identified_sample():
    ...     sample = new_sample([get_service(IDENTIFICATION_KEY)])
    ...     identification = sample.getAnalyses(full_objects=True)[0]
    ...     options = identification.getResultOptions()
    ...     options = filter(lambda o: o["ResultText"] == api.get_title(ecoli), options)
    ...     identification.setResult([str(options[0]["ResultValue"])])
    ...     return sample

    >>> def new_panel(title, breakpoints_table=None, zone_size=False,
    ...               method=METHOD_DIFFUSION_DISK_ID, mic_value=False):
    ...     panel = api.create(bika_setup.astpanels, "ASTPanel", title=title)
    ...     panel.microorganisms = [api.get_uid(ecoli)]
    ...     panel.antibiotics = [api.get_uid(amx), api.get_uid(cip)]
    ...     panel.breakpoints_table = breakpoints_table
    ...     panel.method = method
    ...     panel.disk_content = False
    ...     panel.zone_size = zone_size
    ...     panel.mic_value = mic_value
    ...     panel.selective_reporting = False
    ...     return panel

Each panel is added in a request of its own, so the analyses the view looks up
are not taken from the cache of a previous one:

    >>> def add_panel(sample, panel):
    ...     IAnnotations(request).pop("plone.memoize", None)
    ...     request.form["panel_uid"] = api.get_uid(panel)
    ...     view = AddPanelView(sample, request)
    ...     return view()

    >>> def get_sensitivity(sample):
    ...     analyses = sample.getAnalyses(getKeyword=RESISTANCE_KEY, full_objects=True)
    ...     return analyses[0]

A panel without a breakpoints table and without zone diameter only creates
the sensitivity category analysis:

    >>> panel = new_panel("Categories only")
    >>> sample = new_identified_sample()
    >>> add_panel(sample, panel)
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> sorted(get_ast_group(sensitivity).keys()) == [RESISTANCE_KEY]
    True

Empty values are allowed right away:

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

So the analysis can be submitted once its results are saved, even without a
category for every antibiotic:

    >>> sensitivity.calculateResult(override=True)
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    True

The same applies to a panel with a breakpoints table, but without zone
diameter. No zone diameter is ever saved, so the categories cannot be
inferred:

    >>> panel = new_panel("No zone diameter", breakpoints_table=[api.get_uid(bp_table)])
    >>> sample = new_identified_sample()
    >>> add_panel(sample, panel)
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> BREAKPOINTS_TABLE_KEY in get_ast_group(sensitivity)
    True

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

    >>> sensitivity.calculateResult(override=True)
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    True

A panel with both a breakpoints table and zone diameter leaves the empty
values to the calculation. No zone diameter is entered yet, so the categories
are still required until they are inferred or set:

    >>> complete = new_panel("Complete", breakpoints_table=[api.get_uid(bp_table)], zone_size=True)
    >>> sample = new_identified_sample()
    >>> add_panel(sample, complete)
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    False

    >>> sensitivity.calculateResult(override=True)
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    False

The same applies to the MIC method. Without a breakpoints table there is
nothing to infer a category from:

    >>> panel = new_panel("MIC without breakpoints table", method=METHOD_MIC_ID, mic_value=True)
    >>> sample = new_identified_sample()
    >>> add_panel(sample, panel)
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> MIC_KEY in get_ast_group(sensitivity)
    True

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

While with a breakpoints table, the categories are required until a MIC is
entered:

    >>> panel = new_panel("MIC", breakpoints_table=[api.get_uid(bp_table)], method=METHOD_MIC_ID, mic_value=True)
    >>> sample = new_identified_sample()
    >>> add_panel(sample, panel)
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    False

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    False


A panel added after another one
...............................

A second panel can complete the group of a first one. The empty values the
first panel allowed must not stick then, or the categories could be
submitted empty before the zone diameters are entered, and they would never
be inferred afterwards.

A first panel without breakpoints table nor zone diameter allows the empty
values:

    >>> sample = new_identified_sample()
    >>> add_panel(sample, new_panel("First, categories only"))
    '1 objects affected'

    >>> sensitivity = get_sensitivity(sample)
    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    True

A second panel with the breakpoints table and the zone diameter makes the
categories required again:

    >>> add_panel(sample, complete)
    '1 objects affected'

The sensitivity category analysis of the first panel is reused:

    >>> len(sample.getAnalyses(getKeyword=RESISTANCE_KEY))
    1

    >>> group = get_ast_group(sensitivity)
    >>> sorted(group.keys()) == sorted([BREAKPOINTS_TABLE_KEY, ZONE_SIZE_KEY, RESISTANCE_KEY])
    True

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    False

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    False

    >>> sensitivity.calculateResult(override=True)
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    False

Once the zone diameters are entered, the category is inferred for the
antibiotic with a breakpoint, and the empty value is allowed for the one
without:

    >>> zone = group[ZONE_SIZE_KEY]
    >>> set_zone_sizes(zone, "20")
    >>> zone.calculateResult(override=True)
    True

    >>> cat = get_interim(sensitivity, "AMX").get("value")
    >>> cat == get_sensitivity_category_value("S")
    True

    >>> get_interim(sensitivity, "AMX").get("allow_empty")
    False

    >>> get_interim(sensitivity, "CIP").get("allow_empty")
    True

    >>> isTransitionAllowed(sensitivity, "submit")
    True
