"""The Moon-and-stars instruments: label, faintest V at the dark limb, faintest V at the bright limb. The rule of
thumb `visible()` applies (engine/star_occultations.py and its twin in the page's JS). Kept apart, with no imports,
so the site build can read the table without numpy."""

INSTRUMENTS = {"eye": ("Naked eye", 3.0, 1.0), "binoculars": ("Binoculars", 6.5, 3.5),
               "scope80": ("Small telescope (80 mm)", 8.5, 5.5), "scope200": ("Telescope (200 mm)", 9.5, 7.0)}
