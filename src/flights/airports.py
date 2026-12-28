AIRPORTS = [
    {"iata": "DEL", "city": "Delhi", "name": "Indira Gandhi International Airport", "country": "India"},
    {"iata": "BOM", "city": "Mumbai", "name": "Chhatrapati Shivaji Maharaj International Airport", "country": "India"},
    {"iata": "BLR", "city": "Bengaluru", "name": "Kempegowda International Airport", "country": "India"},
    {"iata": "MAA", "city": "Chennai", "name": "Chennai International Airport", "country": "India"},
    {"iata": "HYD", "city": "Hyderabad", "name": "Rajiv Gandhi International Airport", "country": "India"},
    {"iata": "CCU", "city": "Kolkata", "name": "Netaji Subhas Chandra Bose International Airport", "country": "India"},
    {"iata": "DXB", "city": "Dubai", "name": "Dubai International Airport", "country": "United Arab Emirates"},
    {"iata": "LHR", "city": "London", "name": "London Heathrow Airport", "country": "United Kingdom"},
    {"iata": "SIN", "city": "Singapore", "name": "Singapore Changi Airport", "country": "Singapore"},
    {"iata": "JFK", "city": "New York", "name": "John F. Kennedy International Airport", "country": "United States"},
]


def search_airports(query: str) -> list[dict]:
    q = query.strip().lower()
    if not q:
        return AIRPORTS[:8]
    return [
        airport for airport in AIRPORTS
        if q in airport["iata"].lower()
        or q in airport["city"].lower()
        or q in airport["name"].lower()
        or q in airport["country"].lower()
    ]


def regions_for_route(origin_iata: str | None, destination_iata: str | None) -> list[str]:
    codes = {origin_iata, destination_iata}
    regions = {
        airport["country"]
        for airport in AIRPORTS
        if airport["iata"] in codes
    }
    region_codes = {
        "India": "IN",
        "United States": "US",
    }
    return sorted({region_codes[region] for region in regions if region in region_codes})
