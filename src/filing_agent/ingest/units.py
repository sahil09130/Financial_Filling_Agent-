"""Money units as reports write them, such as `INR crore` or `₹ in million`."""

import re

UNIT = re.compile(r"(?:INR|₹|Rs\.?)\s*(?:in\s+)?(crore|lakh|million|billion)", re.IGNORECASE)
