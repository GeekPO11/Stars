# Planet constants matching swephexp.h
# Note: Chiron (15) requires Swiss Ephemeris .se1 files; omitted for portability.
PLANETS = {
    "Sun":      0,
    "Moon":     1,
    "Mercury":  2,
    "Venus":    3,
    "Mars":     4,
    "Jupiter":  5,
    "Saturn":   6,
    "Uranus":   7,
    "Neptune":  8,
    "Pluto":    9,
    "MeanNode": 10,
}

PLANET_NAMES = {v: k for k, v in PLANETS.items()}

# Zodiac signs in order
SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

SIGN_ELEMENTS = {
    "Aries": "Fire", "Taurus": "Earth", "Gemini": "Air", "Cancer": "Water",
    "Leo": "Fire", "Virgo": "Earth", "Libra": "Air", "Scorpio": "Water",
    "Sagittarius": "Fire", "Capricorn": "Earth", "Aquarius": "Air", "Pisces": "Water",
}

SIGN_MODALITIES = {
    "Aries": "Cardinal", "Taurus": "Fixed", "Gemini": "Mutable", "Cancer": "Cardinal",
    "Leo": "Fixed", "Virgo": "Mutable", "Libra": "Cardinal", "Scorpio": "Fixed",
    "Sagittarius": "Mutable", "Capricorn": "Cardinal", "Aquarius": "Fixed", "Pisces": "Mutable",
}

# Aspect definitions: name -> (ideal_angle_degrees, orb_degrees)
ASPECTS = {
    "Conjunction": (0,   8.0),
    "Opposition":  (180, 8.0),
    "Trine":       (120, 7.0),
    "Square":      (90,  7.0),
    "Sextile":     (60,  5.0),
    "Quincunx":    (150, 3.0),
}

# Minor body planet IDs — tighter orbs applied
MINOR_PLANET_IDS = {9, 10}  # Pluto, MeanNode
MINOR_ORB_FACTOR = 0.6          # multiply standard orb by this for minor bodies

# swisseph calculation flags
# FLG_MOSEPH (4) uses the built-in Moshier analytic ephemeris — no .se1 files needed.
# Accuracy: ~1 arcsecond for planets, sufficient for all astrological use.
SEFLG_MOSEPH = 4
SEFLG_SPEED  = 256
CALC_FLAGS   = SEFLG_MOSEPH | SEFLG_SPEED

# Default ephemeris path (Moshier built-in used if no .se1 files present)
EPHE_PATH = "/home/user/Stars/data/ephe"

# House system codes
HOUSE_SYSTEMS = {
    "P": "Placidus",
    "W": "Whole Sign",
    "K": "Koch",
    "R": "Regiomontanus",
    "C": "Campanus",
    "E": "Equal",
}
