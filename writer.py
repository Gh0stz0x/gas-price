# SPDX-FileCopyrightText: 2024 Cédric Bosdonnat <cedric.bosdonnat@gmail.com>
# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-

import os
from datetime import datetime

# Colormap -> HEX code for OsmAnd GPX
COLOR_HEX = {
    "green":  "#00AA00",
    "yellow": "#CCAA00",
    "blue":   "#0055FF",
    "white":  "#CCCCCC",
    "cyan":   "#00CCCC",
    "orange": "#FF8800",
    "purple": "#8800CC",
    "red":    "#CC0000",
}


class KmlWriter:
    """
    Genera un file KML per Organic Maps / OsmAnd.
    """

    def __init__(self, filepath, name, source, color):
        self.filepath = filepath
        self._fd = open(filepath, "w", encoding="utf-8")
        self.name = name
        self.color = color

        now = datetime.now().isoformat(" ", timespec="minutes")
        self._fd.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://earth.google.com/kml/2.2">
<Document>
  <Style id="placemark-{color}">
    <IconStyle>
      <Icon>
        <href>https://omaps.app/placemarks/placemark-{color}.png</href>
      </Icon>
    </IconStyle>
  </Style>
  <name>{name}</name>
  <visibility>1</visibility>
  <ExtendedData xmlns:mwm="https://omaps.app">
    <mwm:name>
      <mwm:lang code="default">{name}</mwm:lang>
    </mwm:name>
    <mwm:annotation>
    </mwm:annotation>
    <mwm:description>
      <mwm:lang code="en">Generated from {source} data on {now}</mwm:lang>
      <mwm:lang code="fr">Généré à partir des données de {source} à {now}</mwm:lang>
      <mwm:lang code="it">Generato dai dati {source} il {now}</mwm:lang>
      <mwm:lang code="es">Generado a partir de los datos de {source} el {now}</mwm:lang>
    </mwm:description>
    <mwm:accessRules>Local</mwm:accessRules>
  </ExtendedData>
""")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def close(self):
        if not self._fd.closed:
            self._fd.write("""</Document>
</kml>""")
            self._fd.close()

    def writeStation(self, label, update_time, lon, lat, description):
        time_tag = f"\n    <TimeStamp><when>{update_time}</when></TimeStamp>" if update_time else ""
        self._fd.write(f"""  <Placemark>
    <name>{label}</name>{time_tag}
    <styleUrl>#placemark-{self.color}</styleUrl>
    <Point><coordinates>{lon},{lat}</coordinates></Point>
    <ExtendedData xmlns:mwm="https://omaps.app">
      <mwm:name><mwm:lang code="default">{label}</mwm:lang></mwm:name>
      <mwm:description>
        <mwm:lang code="default">{description}</mwm:lang>
        <mwm:lang code="it">{description}</mwm:lang>
      </mwm:description>
      <mwm:icon>Gas</mwm:icon>
    </ExtendedData>
  </Placemark>
""")


# ---------------------------------------------------------------------------
# Macro-categorie, sottocategorie e normalizzazione carburanti
# ---------------------------------------------------------------------------

MACRO_CATEGORY = {
    "Benzina":          "Benzina",
    "Benzina Speciale": "Benzina",
    "Gasolio":          "Gasolio",
    "Gasolio Speciale": "Gasolio",
    "GPL":              "GPL",
    "Metano / GNL":     "Metano",
    "HVO":              "HVO",
    "Idrogeno":         "Idrogeno",
    "Elettrico":        "Elettrico",
    "Altro":            "Altro",
}

MACRO_COLOR = {
    "Benzina":   COLOR_HEX["green"],
    "Gasolio":   COLOR_HEX["yellow"],
    "GPL":       COLOR_HEX["blue"],
    "Metano":    COLOR_HEX["white"],
    "HVO":       COLOR_HEX["orange"],
    "Idrogeno":  COLOR_HEX["purple"],
    "Elettrico": COLOR_HEX["red"],
    "Altro":     COLOR_HEX["yellow"],
}

SUBCATEGORY_COLORS = {
    "Benzina": {
        "Benzina":          COLOR_HEX["green"],
        "Benzina Speciale": COLOR_HEX["cyan"],
    },
    "Gasolio": {
        "Gasolio":          COLOR_HEX["yellow"],
        "Gasolio Speciale": COLOR_HEX["orange"],
    },
    "GPL":       {"GPL": COLOR_HEX["blue"]},
    "Metano":    {"Metano / GNL": COLOR_HEX["white"]},
    "HVO":       {"HVO": COLOR_HEX["orange"]},
    "Idrogeno":  {"Idrogeno": COLOR_HEX["purple"]},
    "Elettrico": {"Elettrico": COLOR_HEX["red"]},
    "Altro":     {"Altro": COLOR_HEX["yellow"]},
}

FUEL_EXACT = {
    "benzina": "Benzina",
    "blue super": "Benzina Speciale",
    "benzina speciale": "Benzina Speciale",
    "benzina speciale 98 ottani": "Benzina Speciale",
    "benzina wr 100": "Benzina Speciale",
    "benzina shell v power": "Benzina Speciale",
    "benzina energy 98 ottani": "Benzina Speciale",
    "benzina plus 98": "Benzina Speciale",
    "benzina 100 ottani": "Benzina Speciale",
    "benzina 102 ottani": "Benzina Speciale",
    "hiq perform b100 ottani": "Benzina Speciale",
    "verde speciale": "Benzina Speciale",
    "gasolio": "Gasolio",
    "gasolio artico": "Gasolio",
    "gasolio alpino": "Gasolio",
    "gasolio gelo": "Gasolio",
    "gasolio artico igloo": "Gasolio",
    "blue diesel": "Gasolio Speciale",
    "blu diesel alpino": "Gasolio Speciale",
    "supreme diesel": "Gasolio Speciale",
    "hi-q diesel": "Gasolio Speciale",
    "hiq perform+": "Gasolio Speciale",
    "gasolio speciale": "Gasolio Speciale",
    "gasolio premium": "Gasolio Speciale",
    "diesel shell v power": "Gasolio Speciale",
    "v-power diesel": "Gasolio Speciale",
    "dieselmax": "Gasolio Speciale",
    "excellium diesel": "Gasolio Speciale",
    "s-diesel": "Gasolio Speciale",
    "gasolio oro diesel": "Gasolio Speciale",
    "gasolio energy d": "Gasolio Speciale",
    "gasolio ecoplus": "Gasolio Speciale",
    "gasolio plus": "Gasolio Speciale",
    "gasolio prestazionale": "Gasolio Speciale",
    "f101": "Gasolio Speciale",
    "f-101": "Gasolio Speciale",
    "e-diesel": "Gasolio Speciale",
    "gp diesel": "Gasolio Speciale",
    "gpl": "GPL",
    "metano": "Metano / GNL",
    "l-gnc": "Metano / GNL",
    "gnl": "Metano / GNL",
    "hvo": "HVO",
}

FUEL_KEYWORDS = [
    (["hvo"], "HVO"),
    (["v-power", "excellium 9", "supreme ben", "especial ben",
      "ultimate", "momentum", "evo ben", "racing", "100 ottani", "98 ottani"], "Benzina Speciale"),
    (["benzina", "super sp", "super 95", "super 98", "sp95", "sp98"], "Benzina"),
    (["v-power d", "excellium d", "supreme d", "blue diesel", "blu diesel",
      "hi-q diesel", "hiq", "energy d", "oro", "premium", "prestazional",
      "speciale", "plus", "ecoplus", "dieselmax", "f101", "f-101", "e-diesel"], "Gasolio Speciale"),
    (["gasolio", "diesel", "gasol"], "Gasolio"),
    (["gpl", "autogas", "lpg"], "GPL"),
    (["metano", "gnl", "gnc", "cng", "lng"], "Metano / GNL"),
    (["idrogeno", "hydrogen", "h2"], "Idrogeno"),
    (["elettr", "electric", "ev ", "ricaric"], "Elettrico"),
]


def normalize_fuel(fuel_raw):
    """Normalizza il nome grezzo del carburante in una sottocategoria standard."""
    fuel_lower = fuel_raw.strip().lower()
    if fuel_lower in FUEL_EXACT:
        return FUEL_EXACT[fuel_lower]
    for keywords, category in FUEL_KEYWORDS:
        if any(kw in fuel_lower for kw in keywords):
            return category
    return "Altro"


class GpxMultiWriter:
    """
    Gestisce la scrittura di più file GPX separati per macro-categoria.
    """

    def __init__(self, out_dir, source):
        self.out_dir = out_dir
        self.source = source
        os.makedirs(out_dir, exist_ok=True)
        self._data = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def writeStation(self, label, dt_iso, lon, lat, description, subcategory, color=None):
        macro = MACRO_CATEGORY.get(subcategory, "Altro")
        if macro not in self._data:
            self._data[macro] = []
        self._data[macro].append((lat, lon, label, subcategory, description, dt_iso, color))

    def close(self):
        now = datetime.now().isoformat(" ", timespec="minutes")
        files_written = []

        for macro, waypoints in self._data.items():
            filename = f"italy_{macro.lower().replace(' / ', '_').replace(' ', '_')}.gpx"
            filepath = os.path.join(self.out_dir, filename)
            subcategory_colors = SUBCATEGORY_COLORS.get(macro, {"Altro": COLOR_HEX["yellow"]})
            used_subcategories = {wp[3] for wp in waypoints}

            with open(filepath, "w", encoding="utf-8") as fd:
                fd.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="pododoo"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:osmand="https://osmand.net"
     xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
     xsi:schemaLocation="http://www.topografix.com/GPX/1/1
       http://www.topografix.com/GPX/1/1/gpx.xsd">
  <metadata>
    <name>Italy - {macro}</name>
    <desc>Generated from {self.source} data on {now}</desc>
  </metadata>
""")
                for lat, lon, label, subcategory, description, dt_iso, dynamic_color in waypoints:
                    color_hex = (
                        dynamic_color
                        if dynamic_color
                        else subcategory_colors.get(subcategory, MACRO_COLOR.get(macro, COLOR_HEX["yellow"]))
                    )
                    time_tag = f"\n    <time>{dt_iso}</time>" if dt_iso else ""
                    fd.write(f"""  <wpt lat="{lat}" lon="{lon}">
    <name>{label}</name>{time_tag}
    <type>{subcategory}</type>
    <desc>{description}</desc>
    <extensions>
      <osmand:color>{color_hex}</osmand:color>
      <osmand:icon>fuel</osmand:icon>
      <osmand:background>circle</osmand:background>
    </extensions>
  </wpt>
""")

                fd.write("  <extensions>\n    <osmand:points_groups>\n")
                for subcat, color_hex in subcategory_colors.items():
                    if subcat in used_subcategories:
                        fd.write(
                            f'      <group name="{subcat}" color="{color_hex}" '
                            f'icon="fuel" background="circle"/>\n'
                        )
                fd.write("    </osmand:points_groups>\n  </extensions>\n</gpx>")

            files_written.append((filename, len(waypoints)))

        return files_written


class GpxWriter:
    """
    Scrive un file GPX unico con gruppi di waypoint OsmAnd.
    """

    GROUPS = {
        "Benzina":          (COLOR_HEX["green"],  "fuel"),
        "Benzina Speciale": (COLOR_HEX["cyan"],   "fuel"),
        "Gasolio":          (COLOR_HEX["yellow"], "fuel"),
        "Gasolio Speciale": (COLOR_HEX["orange"], "fuel"),
        "GPL":              (COLOR_HEX["blue"],   "fuel"),
        "Metano / GNL":     (COLOR_HEX["white"],  "fuel"),
        "HVO":              (COLOR_HEX["orange"], "fuel"),
        "Idrogeno":         (COLOR_HEX["purple"], "fuel"),
        "Elettrico":        (COLOR_HEX["red"],    "fuel"),
        "Altro":            (COLOR_HEX["yellow"], "fuel"),
    }

    def __init__(self, filepath, name, source):
        self.filepath = filepath
        self._fd = open(filepath, "w", encoding="utf-8")
        self.name = name
        self.source = source
        self._waypoints = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def writeStation(self, label, dt_iso, lon, lat, description, subcategory, color=None):
        self._waypoints.append((lat, lon, label, subcategory, description, dt_iso, color))

    def close(self):
        if self._fd.closed:
            return

        now = datetime.now().isoformat(" ", timespec="minutes")
        used_groups = {wp[3] for wp in self._waypoints}

        self._fd.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="pododoo"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:osmand="https://osmand.net">
  <metadata>
    <name>{self.name}</name>
    <desc>Generated from {self.source} data on {now}</desc>
  </metadata>
""")

        for lat, lon, label, subcategory, description, dt_iso, dynamic_color in self._waypoints:
            color_hex = (
                dynamic_color
                if dynamic_color
                else self.GROUPS.get(subcategory, (COLOR_HEX["yellow"], "fuel"))[0]
            )
            time_tag = f"\n    <time>{dt_iso}</time>" if dt_iso else ""
            self._fd.write(f"""  <wpt lat="{lat}" lon="{lon}">
    <name>{label}</name>{time_tag}
    <type>{subcategory}</type>
    <desc>{description}</desc>
    <extensions>
      <osmand:color>{color_hex}</osmand:color>
      <osmand:icon>fuel</osmand:icon>
      <osmand:background>circle</osmand:background>
    </extensions>
  </wpt>
""")

        self._fd.write("  <extensions>\n    <osmand:points_groups>\n")
        for group_name, (color_hex, icon) in self.GROUPS.items():
            if group_name in used_groups:
                self._fd.write(
                    f'      <group name="{group_name}" color="{color_hex}" '
                    f'icon="{icon}" background="circle"/>\n'
                )
        self._fd.write("    </osmand:points_groups>\n  </extensions>\n</gpx>")
        self._fd.close()
