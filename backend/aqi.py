"""AQI calculation (CPCB method).

Step 1. For each pollutant find its band in BREAKPOINTS and work out a sub-index:
        sub-index = (I_high - I_low) / (B_high - B_low) * (value - B_low) + I_low
Step 2. AQI = the largest sub-index.   Needs 3 or more pollutants, including PM2.5 or PM10.
To change the formula, change the numbers below.
"""
# (form field, name, unit)
FIELDS = [('pm25', 'PM2.5', 'ug/m3'), ('pm10', 'PM10', 'ug/m3'), ('no2', 'NO2', 'ug/m3'),
          ('so2', 'SO2', 'ug/m3'), ('co', 'CO', 'mg/m3'), ('o3', 'O3', 'ug/m3')]

# AQI range of the six bands (the same for every pollutant)
INDEX_RANGES = [(0, 50), (51, 100), (101, 200), (201, 300), (301, 400), (401, 500)]

# Concentration range (B_low, B_high) of the six bands for each pollutant
BREAKPOINTS = {
    'PM2.5': [(0, 30), (31, 60), (61, 90), (91, 120), (121, 250), (251, 380)],
    'PM10':  [(0, 50), (51, 100), (101, 250), (251, 350), (351, 430), (431, 510)],
    'NO2':   [(0, 40), (41, 80), (81, 180), (181, 280), (281, 400), (401, 520)],
    'SO2':   [(0, 40), (41, 80), (81, 380), (381, 800), (801, 1600), (1601, 2400)],
    'CO':    [(0, 1.0), (1.1, 2.0), (2.1, 10), (10.1, 17), (17.1, 34), (34.1, 51)],
    'O3':    [(0, 50), (51, 100), (101, 168), (169, 208), (209, 748), (749, 999)],
}

# (highest AQI, name, colour)
CATEGORIES = [(50, 'Good', '#00b050'), (100, 'Satisfactory', '#92d050'), (200, 'Moderate', '#f2c200'),
              (300, 'Poor', '#ff8c00'), (400, 'Very Poor', '#e53935'), (500, 'Severe', '#8e1b1b')]

ADVICE = {
    'Good': 'The air is clean. Outdoor activity is fine.',
    'Satisfactory': 'The air is acceptable. Very sensitive people may feel slight discomfort.',
    'Moderate': 'Children, older people and people with asthma should limit long outdoor activity.',
    'Poor': 'Breathing discomfort is likely. Reduce time outdoors and wear a mask.',
    'Very Poor': 'Avoid outdoor exercise. Keep children and older people indoors.',
    'Severe': 'Stay indoors and follow health advisories. See a doctor if breathing is difficult.',
}


# Form / database input limit (matches app.py VALUE regex and MySQL DECIMAL(5,2))
MAX_FORM_VALUE = 999.99

# Rich metadata for each pollutant (used beside inputs, in the formula section, and in the right-side guide)
POLLUTANT_INFO = {
    'PM2.5': {
        'full_name': 'Fine Particulate Matter',
        'subtitle': 'Particles ≤ 2.5 µm',
        'unit_label': 'µg/m³',
        'period': '24-hour avg',
        'rounding': 'Nearest whole number',
        'range_min': 0,
        'range_max': 380,
        'cpcb_max': 380,
        'range_label': '0 – 380 µg/m³',
        'placeholder': 'e.g. 45.25',
        'priority': 'PM2.5 or PM10 required',
        'what': 'Tiny airborne particles about 30× thinner than a human hair that can reach deep into the lungs and bloodstream.',
        'sources': 'Vehicle exhaust, power plants, industry, wood & crop burning.',
        'health': 'Triggers asthma, coughing, lung irritation and heart strain at high levels.',
    },
    'PM10': {
        'full_name': 'Coarse Particulate Matter',
        'subtitle': 'Particles ≤ 10 µm',
        'unit_label': 'µg/m³',
        'period': '24-hour avg',
        'rounding': 'Nearest whole number',
        'range_min': 0,
        'range_max': 510,
        'cpcb_max': 510,
        'range_label': '0 – 510 µg/m³',
        'placeholder': 'e.g. 80.50',
        'priority': 'PM2.5 or PM10 required',
        'what': 'Inhalable dust and smoke particles smaller than 10 micrometres that irritate the nose, throat and upper airways.',
        'sources': 'Road dust, construction sites, mining, quarries and unpaved roads.',
        'health': 'Causes eye/throat irritation, wheezing and reduced breathing comfort.',
    },
    'NO2': {
        'full_name': 'Nitrogen Dioxide',
        'subtitle': 'Reddish-brown gas',
        'unit_label': 'µg/m³',
        'period': '24-hour avg',
        'rounding': 'Nearest whole number',
        'range_min': 0,
        'range_max': 520,
        'cpcb_max': 520,
        'range_label': '0 – 520 µg/m³',
        'placeholder': 'e.g. 40.00',
        'priority': 'Optional (3 total min)',
        'what': 'A reactive gas formed when fuel burns at high temperatures; also helps create smog and ground-level ozone.',
        'sources': 'Cars, trucks, buses, diesel generators and industrial boilers.',
        'health': 'Inflames airways and lowers resistance to respiratory infections.',
    },
    'SO2': {
        'full_name': 'Sulphur Dioxide',
        'subtitle': 'Sharp colourless gas',
        'unit_label': 'µg/m³',
        'period': '24-hour avg',
        'rounding': 'Nearest whole number',
        'range_min': 0,
        'range_max': 999.99,
        'cpcb_max': 2400,
        'range_label': '0 – 999.99 µg/m³',
        'range_note': 'Form/DB limit is 999.99; CPCB Severe band extends to 2400.',
        'placeholder': 'e.g. 18.00',
        'priority': 'Optional (3 total min)',
        'what': 'A pungent gas produced when sulphur-containing fuels burn. Contributes to acid rain and fine particle formation.',
        'sources': 'Coal/oil power plants, metal smelting, refineries and factories.',
        'health': 'Constricts airways quickly, especially affecting people with asthma.',
    },
    'CO': {
        'full_name': 'Carbon Monoxide',
        'subtitle': 'Odourless toxic gas',
        'unit_label': 'mg/m³',
        'period': '8-hour avg',
        'rounding': '1 decimal place (0.1)',
        'range_min': 0,
        'range_max': 51,
        'cpcb_max': 51,
        'range_label': '0 – 51 mg/m³',
        'placeholder': 'e.g. 1.20',
        'priority': 'Optional (3 total min)',
        'what': 'A colourless, odourless gas produced by incomplete burning of petrol, diesel, gas, wood or coal. Measured in mg/m³.',
        'sources': 'Traffic congestion, older vehicles, wood stoves and indoor heaters.',
        'health': 'Reduces oxygen carried by the blood, causing headache and fatigue.',
    },
    'O3': {
        'full_name': 'Ground-Level Ozone',
        'subtitle': 'Photochemical smog gas',
        'unit_label': 'µg/m³',
        'period': '8-hour avg',
        'rounding': 'Nearest whole number',
        'range_min': 0,
        'range_max': 999,
        'cpcb_max': 999,
        'range_label': '0 – 999 µg/m³',
        'placeholder': 'e.g. 55.00',
        'priority': 'Optional (3 total min)',
        'what': 'Unlike the high-altitude ozone layer that blocks UV rays, ground-level ozone forms when sunlight reacts with vehicle and factory gases.',
        'sources': 'Formed in air from NO2 and volatile organic compounds in sunlight.',
        'health': 'Causes chest tightness, coughing and worsens asthma during sunny afternoons.',
    },
}

# Fixed constants explained alongside the formula
CONSTANTS_SUMMARY = [
    {'label': 'Minimum pollutants', 'value': '3 required', 'note': 'At least one must be PM2.5 or PM10.'},
    {'label': 'Final AQI rule', 'value': 'max(sub-indices)', 'note': 'Highest single pollutant decides overall AQI.'},
    {'label': 'AQI scale cap', 'value': '0 – 500', 'note': 'Values above top breakpoint are capped at 500.'},
    {'label': 'Rounding rule (Cₚ)', 'value': 'CO → 0.1 | Others → 1', 'note': 'CPCB rounding before linear interpolation.'},
    {'label': 'Averaging period', 'value': '24 hr / 8 hr', 'note': '8 hr for CO & O3; 24 hr for PM2.5, PM10, NO2, SO2.'},
    {'label': 'Form / DB limit', 'value': '0 – 999.99', 'note': 'Up to 3 digits & 2 decimals (DECIMAL(5,2)).'},
]

CATEGORY_MEANINGS = {
    'Good': 'Minimal impact',
    'Satisfactory': 'Minor breathing discomfort to sensitive people',
    'Moderate': 'Discomfort to people with lungs, asthma & heart disease',
    'Poor': 'Breathing discomfort to most people on prolonged exposure',
    'Very Poor': 'Respiratory illness on prolonged exposure',
    'Severe': 'Affects healthy people; seriously impacts existing illness',
}


def category_of(aqi):
    """Return (name, colour) for an AQI number."""
    for highest, name, colour in CATEGORIES:
        if aqi <= highest:
            return name, colour
    return CATEGORIES[-1][1], CATEGORIES[-1][2]


def field_details():
    """Combined list of pollutant metadata + breakpoints for forms, formula UI, and sidebar."""
    details = []
    for field, name, unit in FIELDS:
        info = POLLUTANT_INFO[name]
        bands = []
        for (b_low, b_high), (i_low, i_high), (_, cat_name, colour) in zip(BREAKPOINTS[name], INDEX_RANGES, CATEGORIES):
            bands.append({
                'b_low': b_low, 'b_high': b_high,
                'i_low': i_low, 'i_high': i_high,
                'category': cat_name, 'colour': colour,
            })
        details.append({
            'field': field,
            'name': name,
            'unit': unit,
            **info,
            'bands': bands,
        })
    return details


def breakpoint_rows():
    """Rows of AQI bands with breakpoint ranges for every pollutant (for reference tables)."""
    rows = []
    for idx, ((i_low, i_high), (_, cat_name, colour)) in enumerate(zip(INDEX_RANGES, CATEGORIES)):
        ranges = {}
        for _, name, _ in FIELDS:
            b_low, b_high = BREAKPOINTS[name][idx]
            ranges[name] = {'b_low': b_low, 'b_high': b_high}
        rows.append({
            'i_low': i_low,
            'i_high': i_high,
            'category': cat_name,
            'colour': colour,
            'meaning': CATEGORY_MEANINGS[cat_name],
            'ranges': ranges,
        })
    return rows


def sub_index(pollutant, value):
    """Sub-index of one pollutant, with the numbers used (so the page can show the working)."""
    is_co = pollutant == 'CO'
    used = int(value * 10 + 0.5) / 10 if is_co else int(value + 0.5)   # CPCB rounding
    for (b_low, b_high), (i_low, i_high) in zip(BREAKPOINTS[pollutant], INDEX_RANGES):
        if used <= b_high:
            break
    raw_index = (i_high - i_low) / (b_high - b_low) * (used - b_low) + i_low
    rounded = int(raw_index + 0.5)
    info = POLLUTANT_INFO[pollutant]
    return {
        'index': min(500, rounded),
        'raw_index': round(raw_index, 2),
        'capped': rounded > 500,
        'above_breakpoint': used > b_high,
        'used': used,
        'b_low': b_low, 'b_high': b_high,
        'i_low': i_low, 'i_high': i_high,
        'rounding_rule': info['rounding'],
        'period': info['period'],
        'unit_label': info['unit_label'],
        'range_label': info['range_label'],
    }


def calculate(values):
    """values = {'PM2.5': 45.5, 'PM10': 80, ...}. Returns the AQI and the working."""
    if len(values) < 3 or not ('PM2.5' in values or 'PM10' in values):
        raise ValueError('Enter at least 3 pollutants, including PM2.5 or PM10.')
    units = {name: unit for _, name, unit in FIELDS}
    rows = []
    for pollutant, value in values.items():
        part = sub_index(pollutant, value)
        category, colour = category_of(part['index'])
        rows.append({'pollutant': pollutant, 'value': value, 'unit': units[pollutant],
                     'category': category, 'colour': colour, **part})
    rows.sort(key=lambda r: -r['index'])
    main = rows[0]                                  # the largest sub-index decides the AQI
    return {'aqi': main['index'], 'category': main['category'], 'colour': main['colour'],
            'main': main['pollutant'], 'advice': ADVICE[main['category']], 'rows': rows}


# (highest AQI, sky colour, haze strength) - used to colour the illustrated sky
SKIES = [(50, '#8fd3f4', 0), (100, '#a9d6e5', 0.08), (200, '#cdd3c4', 0.2),
         (300, '#d9b98a', 0.34), (400, '#b78a73', 0.46), (500, '#8a6a68', 0.58)]


def sky(aqi_value):
    """The sky gets browner and the factory smoke thicker as the AQI rises."""
    for highest, colour, haze in SKIES:
        if aqi_value <= highest:
            break
    return {'colour': colour, 'haze': haze, 'smoke': round(min(0.95, 0.2 + aqi_value / 450), 2)}
