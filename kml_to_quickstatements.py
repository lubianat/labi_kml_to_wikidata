# KML reader
import functools
import sys
import xml.etree.ElementTree as ET

import requests
import reverse_geocoder as rg


@functools.lru_cache(maxsize=None)
def get_qid_from_country_code(iso2_code):
    """Get Wikidata QID from ISO 3166-1 alpha-2 country code"""
    # Pre-defined cache for common Latin American countries
    # Instead of hitting the web for
    # url = f"https://tools.wmflabs.org/hub/P297:{iso2_code}?site=wikidata"
    country_cache = {
        "BR": "Q155",  # Brazil
        "MX": "Q96",  # Mexico
        "AR": "Q414",  # Argentina
        "CO": "Q739",  # Colombia
        "PE": "Q419",  # Peru
        "VE": "Q717",  # Venezuela
        "CL": "Q298",  # Chile
        "EC": "Q736",  # Ecuador
        "GT": "Q774",  # Guatemala
        "BO": "Q750",  # Bolivia
        "DO": "Q786",  # Dominican Republic
        "HN": "Q783",  # Honduras
        "PY": "Q733",  # Paraguay
        "SV": "Q792",  # El Salvador
        "NI": "Q811",  # Nicaragua
        "CR": "Q800",  # Costa Rica
        "PA": "Q804",  # Panama
        "UY": "Q77",  # Uruguay
        "GY": "Q734",  # Guyana
        "SR": "Q730",  # Suriname
        "GF": "Q3769",  # French Guiana
        "PR": "Q1183",  # Puerto Rico
        "CU": "Q241",  # Cuba
        "HT": "Q790",  # Haiti
        "JM": "Q766",  # Jamaica
        "TT": "Q754",  # Trinidad and Tobago
        "BS": "Q778",  # Bahamas
        "BB": "Q244",  # Barbados
        "LC": "Q760",  # Saint Lucia
        "VC": "Q757",  # Saint Vincent and the Grenadines
        "GD": "Q769",  # Grenada
        "AG": "Q781",  # Antigua and Barbuda
        "DM": "Q784",  # Dominica
        "BZ": "Q242",  # Belize
    }

    if iso2_code in country_cache:
        return country_cache[iso2_code]

    # Fall back to web request for unknown codes
    url = f"https://tools.wmflabs.org/hub/P297:{iso2_code}?site=wikidata"
    print(f"Fetching from web: {url}")
    user_agent = "KML to QuickStatements script (User:TiagoLubiana)"
    headers = {"User-Agent": user_agent}

    try:
        response = requests.get(url, headers=headers, allow_redirects=True, timeout=10)
        if response.status_code == 200:
            # Extract the Wikidata ID from the redirect URL
            wikidata_id = response.url.split("/")[-1]
            return wikidata_id
        else:
            print(f"Error fetching Wikidata ID for {iso2_code}: {response.status_code}")
            return None
    except requests.exceptions.RequestException as e:
        print(f"Network error for {iso2_code}: {e}")
        return None


def parse_kml_file(kml_file):
    """Parse KML file and extract placemark data"""
    tree = ET.parse(kml_file)
    root = tree.getroot()

    # KML namespace
    ns = {"kml": "http://www.opengis.net/kml/2.2"}

    all_coords = []
    placemarks_list = []

    # First pass: collect all coordinates and placemark data
    for placemark in root.findall(".//kml:Placemark", ns):
        name_element = placemark.find("kml:name", ns)
        if name_element is None or name_element.text is None:
            print("Warning: Placemark without name, skipping")
            continue

        name = name_element.text.strip()

        coordinates_element = placemark.find(".//kml:coordinates", ns)
        if coordinates_element is None or coordinates_element.text is None:
            print(f"Warning: Placemark '{name}' has no coordinates, skipping")
            continue

        coordinates = coordinates_element.text.strip()

        try:
            # Format: "longitude,latitude,altitude"
            coord_parts = coordinates.split(",")
            if len(coord_parts) < 2:
                print(
                    f"Warning: Invalid coordinates for '{name}': {coordinates}, skipping"
                )
                continue

            lon = float(coord_parts[0])
            lat = float(coord_parts[1])

            all_coords.append((lat, lon))
            placemarks_list.append({"name": name, "latitude": lat, "longitude": lon})
        except (ValueError, IndexError) as e:
            print(f"Error parsing coordinates for '{name}': {coordinates} - {e}")
            continue

    print(f"Found {len(placemarks_list)} valid placemarks")

    if not placemarks_list:
        print("No valid placemarks found")
        return []

    # Batch reverse geocoding
    print("Performing batch reverse geocoding...")
    country_results = rg.search(all_coords)

    # Process results
    entries = []
    for placemark, country_info in zip(placemarks_list, country_results):
        code = country_info.get("cc", "")
        if not code:
            print(f"Warning: No country code found for {placemark['name']}")
            continue

        qid = get_qid_from_country_code(code)
        if qid is None:
            print(
                f"Warning: Could not get QID for country code {code} at {placemark['name']}"
            )
            continue

        entries.append(
            {
                "name": placemark["name"],
                "description": "imaging facility in Latin America",
                "latitude": placemark["latitude"],
                "longitude": placemark["longitude"],
                "country": qid,
                "part_of": "Q138460448",  # Latin American Bioimaging
                "instance_of": "Q139806488",  # imaging facility
            }
        )

    print(f"Successfully processed {len(entries)} entries")
    return entries


def generate_quickstatements(entries, output_file="quickstatements.txt"):
    """Generate QuickStatements commands from entries"""
    qs_lines = []

    for entry in entries:
        qs_block = f"""
CREATE
LAST|Lmul|"{entry['name']}"
LAST|Len|"{entry['name']}"
LAST|Den|"{entry['description']}"
LAST|P463|{entry['part_of']}|S854|"https://labi.lat/core-facilities/"
LAST|P31|{entry['instance_of']}
LAST|P17|{entry['country']}
LAST|P625|@{entry['latitude']}/{entry['longitude']}|S854|"https://labi.lat/core-facilities/"
"""
        qs_lines.append(qs_block)

    qs = "\n".join(qs_lines)

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(qs)

    print(f"QuickStatements written to {output_file}")
    return qs


def main():
    kml_file = "Imaging Facilities in Latin America.kml"

    print(f"Processing {kml_file}...")

    try:
        entries = parse_kml_file(kml_file)

        if entries:
            generate_quickstatements(entries)
            print(
                f"\n✅ Success! Generated QuickStatements for {len(entries)} facilities"
            )
        else:
            print("❌ No entries were processed")
            sys.exit(1)

    except FileNotFoundError:
        print(f"❌ Error: Could not find file '{kml_file}'")
        sys.exit(1)
    except ET.ParseError as e:
        print(f"❌ Error parsing KML file: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
