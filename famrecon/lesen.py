"""Tabellen einlesen: Excel-Zeilen nach Spaltenzuordnung in eintrag/feld.

    famrecon spalten datei.xlsx                 Blaetter und Ueberschriften zeigen
    famrecon bau zuordnung.toml datei.xlsx ...  in projekt.db einlesen

Die Zuordnung (TOML) nennt je Register das Blatt und je Spalte den Feldnamen.
Mehrere Spalten koennen ein Feld bilden ("S-AN" = "paten"); die Werte werden
mit " | " verbunden. Was in `leer` steht ("k.A.", "—"), gilt als nicht
angegeben: `wert` bleibt leer, `roh` behaelt den Zellinhalt.

Eine Spalte kann einen festen Wert tragen: `P = "kind_geschlecht=m"`,
`Q = "kind_geschlecht=w"`. Ist die Zelle angekreuzt (nicht leer, nicht 0),
bekommt das Feld den Wert hinter dem Gleichheitszeichen.

Hat eine Tabelle zwei Kopfzeilen (oben die Gruppe, etwa "Vater", darunter das
Feld, etwa "Vorname"), steht im Register `kopfzeilen = 2`. Die Ueberschrift
einer Spalte ist dann "Gruppe: Feld"; die Gruppe gilt nach rechts weiter, bis
die naechste beginnt. Wo das nicht stimmt, nennt `[register.<name>.titel]` die
Ueberschrift selbst (`AC = "legalisiert"`).

Schreibt ein Autor Vornamen abgekuerzt, loest `[allgemein.vornamen]` sie fuer
den Vergleich auf (`"M." = "Maria"`, nach Geschlecht verschieden als Liste
`"Jos." = ["Joseph", "Josepha"]`). Der Wortlaut der Zelle bleibt stehen.

Wie die Fundstelle eines Eintrags heisst, kann das Register als Muster nennen:
`fundstelle = "Taufe {jahr}/{lfd_nr}, Seite {seite}"` (Feldnamen der Zuordnung,
dazu {jahr} und {zeile}); sie steht dann als Feld `zitat` am Eintrag. Ebenso
der Titel der Quelle: `quelle = "Taufbuch 1750-1800"` statt Dateiname und Blatt.
Stehen im Eheregister Scheidungen zwischen den Trauungen, nennt das Register ein
Muster auf das Feld kb: `scheidung = "Scheidbrief|Trennungsschein"`; solche
Eintraege werden keine Trauung, sondern die Scheidung des Paares (GEDCOM: DIV).
Zeilen ohne Person und ohne Datum (etwa eine Summenzeile) werden gemeldet und
uebersprungen.

Nichts wird verworfen: Jede Zelle wird zusaetzlich gespeichert (Tabelle
zelle, Ueberschriften in kopf), auch in Spalten, die die Zuordnung nicht
nennt; diese kommen in der GEDCOM in den Text der Fundstelle. Wer eine
Spalte wirklich nicht will, schreibt `X = ""`.
"""
import collections
import datetime as dt
import json
import re
import sys
import tomllib
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

from . import katalog, normalform
from .i18n import _

TRENNER = " | "
NICHT_ANGEKREUZT = {"0", "-", "nein", "no", "false", "falsch"}


def zuordnung_laden(pfad):
    """TOML-Zuordnung lesen; Spaltenbereiche wie 'S-AN' werden zu Indexlisten aufgeloest, `leer` bekommt einen Standard."""
    with open(pfad, "rb") as f:
        z = tomllib.load(f)
    z.setdefault("allgemein", {}).setdefault("leer", [])
    for name, reg in z.get("register", {}).items():
        reg["_spalten"] = _spalten_aufloesen(reg["spalten"])
        reg.setdefault("register", name)          # Abschnitt taufe_2 -> Register taufe
    return z


def _spalten_aufloesen(spalten):
    """{"A": "x", "S-AN": "paten", "P": "kind_geschlecht=m"} -> [(feldname, [spaltenindex, ...], fester_wert), ...]"""
    out = []
    for schluessel, feld in spalten.items():
        if "-" in schluessel:
            von, bis = schluessel.split("-", 1)
            idx = list(range(column_index_from_string(von.strip()),
                             column_index_from_string(bis.strip()) + 1))
        else:
            idx = [column_index_from_string(schluessel.strip())]
        feld, _gl, fest = feld.partition("=")
        out.append((feld.strip(), idx, fest.strip() if _gl else None))
    return out


def bereinigen(zelle, leerwoerter):
    """Zellinhalt -> (wert, roh). Datumszellen werden ISO, Zahlen Text."""
    if zelle is None:
        return None, None
    if isinstance(zelle, dt.datetime):
        roh = zelle.isoformat()
        return zelle.date().isoformat(), roh
    if isinstance(zelle, dt.date):
        return zelle.isoformat(), zelle.isoformat()
    if isinstance(zelle, float) and zelle.is_integer():
        zelle = int(zelle)
    roh = str(zelle)
    wert = re.sub(r"\s+", " ", roh).strip()
    if not wert or wert in leerwoerter:
        return None, roh
    return wert, roh


def jahr_aus(wert):
    """Jahr (vier Ziffern am Anfang) aus einem Datumswert oder None."""
    m = re.match(r"(\d{4})", wert or "")
    return int(m.group(1)) if m else None


def _csv_lesen(pfad):
    """CSV/TSV: Trennzeichen und Kodierung raten. -> [tuple, ...] inklusive Kopfzeile."""
    import csv
    roh = Path(pfad).read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = roh.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialekt = csv.Sniffer().sniff(text[:4000], delimiters=";,\t|")
    except csv.Error:
        dialekt = csv.excel
        dialekt.delimiter = ";" if text.count(";") > text.count(",") else ","
    return [tuple((c if c != "" else None) for c in r) for r in csv.reader(text.splitlines(), dialekt)]


_CACHE = {}


def _tabellen(pfad):
    """-> {blattname: [zeilen]} fuer xlsx, oder ein Blatt (Dateiname ohne Endung) fuer csv/tsv.
    Einmal gelesen, dann aus dem Speicher (Schluessel: Pfad und Aenderungszeit), weil Zuordnung
    und Einlesen dieselbe Datei mehrfach brauchen."""
    pfad = Path(pfad)
    schluessel = (str(pfad.resolve()), pfad.stat().st_mtime_ns)
    if schluessel in _CACHE:
        return _CACHE[schluessel]
    if pfad.suffix.lower() in (".csv", ".tsv", ".txt"):
        out = {pfad.stem: _csv_lesen(pfad)}
    else:
        wb = openpyxl.load_workbook(pfad, read_only=True, data_only=True)
        out = {ws.title: list(ws.iter_rows(values_only=True)) for ws in wb.worksheets}
        wb.close()
    _CACHE.clear()                      # nur die zuletzt gelesene Datei behalten: Speicher
    _CACHE[schluessel] = out
    return out


def blaetter(pfad):
    """Blaetter mit Kopfzeile und Zeilenzahl, fuer `famrecon spalten`."""
    out = []
    for titel, zeilen in _tabellen(pfad).items():
        kopf = zeilen[0] if zeilen else ()
        n = sum(1 for r in zeilen[1:] if any(c is not None for c in r))
        out.append((titel, n, [(get_column_letter(i + 1), re.sub(r"\s+", " ", str(k)).strip())
                               for i, k in enumerate(kopf) if k is not None]))
    return out


def zeilen_lesen(pfad, blatt, kopfzeilen=1):
    """Alle nicht leeren Datenzeilen eines Blatts: (zeilennummer, tuple). `kopfzeilen`: so viele Zeilen oben sind Ueberschrift."""
    tabellen = _tabellen(pfad)
    if blatt not in tabellen:
        raise SystemExit(_("Blatt '{blatt}' fehlt in {datei}; vorhanden: {blaetter}").format(blatt=blatt, datei=pfad, blaetter=list(tabellen)))
    for nr, r in enumerate(tabellen[blatt][kopfzeilen:], start=kopfzeilen + 1):
        if any(c is not None for c in r):
            yield nr, r


def kopf_bilden(zeilen, kopfzeilen=1, titel=None):
    """Die Ueberschriften eines Blatts als eine Zeile. Bei mehreren Kopfzeilen "Gruppe: Feld": die oberen Zeilen nennen
    die Gruppe nur in ihrer ersten Spalte, sie gilt nach rechts weiter. `titel` ({"AC": "legalisiert"}) geht vor."""
    kopf = [list(r) for r in zeilen[:kopfzeilen]] or [[]]
    breite = max(len(r) for r in kopf)
    text = lambda z: re.sub(r"\s+", " ", str(z)).strip() if z is not None else ""
    out = []
    gruppen = [""] * (len(kopf) - 1)
    for i in range(breite):
        teile = []
        for n, r in enumerate(kopf[:-1]):
            if i < len(r) and text(r[i]):
                gruppen[n] = text(r[i])
            teile.append(gruppen[n])
        feld = text(kopf[-1][i]) if i < len(kopf[-1]) else ""
        out.append(": ".join(t for t in teile + [feld] if t) or None)
    for spalte, t in (titel or {}).items():
        i = column_index_from_string(spalte.strip()) - 1
        out += [None] * (i + 1 - len(out))
        out[i] = t
    return tuple(out)


def zeile_zu_feldern(reihe, spalten, leerwoerter):
    """Eine Tabellenzeile -> {feldname: (wert, roh)} nach der Zuordnung."""
    felder = {}
    for feld, idx, fest in spalten:
        if not feld:                                   # X = "": bewusst weggelassen
            continue
        werte, rohs = [], []
        for i in idx:
            zelle = reihe[i - 1] if i - 1 < len(reihe) else None
            w, r = bereinigen(zelle, leerwoerter)
            if fest is not None and w:                 # angekreuzt -> fester Wert
                w = fest if w.lower() not in NICHT_ANGEKREUZT else None
            if w:
                werte.append(w)
            if r is not None:
                rohs.append(r)
        if werte or rohs:
            alt = felder.get(feld)
            if alt:
                werte = ([alt[0]] if alt[0] else []) + werte
                rohs = ([alt[1]] if alt[1] else []) + rohs
            felder[feld] = (TRENNER.join(werte) if werte else None,
                            TRENNER.join(rohs) if rohs else None)
    return felder


def kopf_und_weglassen(kopf, spalten):
    """-> ({spalte: ueberschrift}, {zugeordnete spalten}, {spalten mit X = ""})."""
    weg = {i for f, idx, _w in spalten if not f for i in idx}
    zu = {i for f, idx, _w in spalten if f for i in idx}
    titel = {i: (re.sub(r"\s+", " ", str(k)).strip() if k is not None else "") or get_column_letter(i)
             for i, k in enumerate(kopf, start=1)}
    return titel, zu, weg


def unbekannte_felder(zuordnung):
    """Feldnamen der Zuordnung, die der Katalog nicht kennt: [(register, feld)]."""
    from . import katalog
    out = []
    for register, reg in zuordnung.get("register", {}).items():
        out += [(register, f) for f, _i, _w in reg["_spalten"]
                if f and (register not in katalog.REGISTER or not katalog.bekannt(register, f))]
    return out


def einlesen(con, zuordnung, dateien, korrekturen=None):
    """Alle Register aus den Dateien in die DB. Gibt {register: zeilen} zurueck.
    `korrekturen`: Berichtigungen einzelner Zellen (korrektur.laden); passt eine nicht zur Tabelle, Abbruch."""
    from . import korrektur
    korrekturen = korrekturen or []
    wert_von = lambda zelle: bereinigen(zelle, ())[0]
    k_fehler = []
    leer = set(zuordnung["allgemein"]["leer"])
    zaehler = {}
    jetzt = dt.datetime.now().isoformat(timespec="seconds")
    for tabelle in ("zuordnung", "kind", "familie", "identitaet", "person", "korrektur"):
        con.execute(f"DELETE FROM {tabelle}")
    for datei in dateien:
        datei = Path(datei)
        wb_blaetter = [b for b, _, _ in blaetter(datei)]
        for _abschnitt, reg in zuordnung["register"].items():
            register = reg["register"]
            if reg["blatt"] not in wb_blaetter:
                continue
            if reg.get("datei") and reg["datei"] != datei.name:
                continue
            con.execute("DELETE FROM quelle WHERE datei=? AND blatt=?",
                        (datei.name, reg["blatt"]))
            cur = con.execute(
                "INSERT INTO quelle(datei, blatt, register, zeilen, gelesen_am) "
                "VALUES (?,?,?,0,?)", (datei.name, reg["blatt"], register, jetzt))
            qid = cur.lastrowid
            n = 0
            kopfzeilen = int(reg.get("kopfzeilen", 1))
            kopf = kopf_bilden(_tabellen(datei)[reg["blatt"]], kopfzeilen, reg.get("titel"))
            titel, zu, weg = kopf_und_weglassen(kopf, reg["_spalten"])
            con.executemany("INSERT INTO kopf(quelle, spalte, titel, zugeordnet) VALUES (?,?,?,?)",
                            [(qid, i, t, int(i in zu)) for i, t in titel.items() if i not in weg])
            plan = {}
            if korrekturen:
                plan, f = korrektur.fuer_blatt(korrekturen, datei.name, reg["blatt"], kopf,
                                               list(zeilen_lesen(datei, reg["blatt"], kopfzeilen)), wert_von)
                k_fehler += f
            for zeilennr, reihe in zeilen_lesen(datei, reg["blatt"], kopfzeilen):
                reihe, berichtigt, f = korrektur.anwenden(reihe, zeilennr, plan, wert_von)
                k_fehler += f
                felder = zeile_zu_feldern(reihe, reg["_spalten"], leer)
                gruppen = katalog.PFLICHT_GRUPPEN.get(register, [])
                if gruppen and not any((felder.get(f) or (None,))[0] for g in gruppen for f in g):
                    # weder Person noch Datum (z. B. Summenzeile unter der Tabelle): kein Eintrag, aber gemeldet
                    print(f"uebersprungen: {datei.name} / {reg['blatt']}, Zeile {zeilennr}: keine Person, kein Datum",
                          file=sys.stderr)
                    continue
                if reg.get("scheidung") and re.search(reg["scheidung"], (felder.get("kb") or ("",))[0] or "", re.I):
                    felder["ereignis"] = ("scheidung", None)        # kein Traueintrag: Scheidung des Paares (Zuordnung: scheidung)
                jmt = None
                for leit in reg.get("leitdatum", []):
                    jmt = normalform.datum_zerlegen((felder.get(leit) or (None,))[0])
                    if jmt:
                        break
                if not jmt and felder.get("jahr", (None,))[0]:
                    jmt = normalform.datum_zerlegen(felder["jahr"][0])
                jahr, monat, tag = jmt or (None, None, None)
                if reg.get("fundstelle") and not felder.get("zitat", (None,))[0]:
                    werte = collections.defaultdict(str, {k: v[0] or "" for k, v in felder.items()})
                    werte.update(jahr=str(jahr or ""), zeile=str(zeilennr))
                    felder["zitat"] = (re.sub(r"\s+", " ", reg["fundstelle"].format_map(werte)).strip(), None)
                eid = con.execute(
                    "INSERT INTO eintrag(quelle, register, zeile, jahr, monat, tag) VALUES (?,?,?,?,?,?)",
                    (qid, register, zeilennr, jahr, monat, tag)).lastrowid
                con.executemany(
                    "INSERT INTO feld(eintrag, name, wert, roh) VALUES (?,?,?,?)",
                    [(eid, name, w, r) for name, (w, r) in felder.items()])
                con.executemany("INSERT INTO zelle(eintrag, spalte, roh) VALUES (?,?,?)",
                                [(eid, i, r) for i, c in enumerate(reihe, start=1)
                                 if i not in weg and (r := bereinigen(c, ())[1]) and r.strip()])
                con.executemany("INSERT INTO korrektur(eintrag, spalte, alt, neu, quelle, stand) VALUES (?,?,?,?,?,?)",
                                [(eid, *b) for b in berichtigt])
                n += 1
            con.execute("UPDATE quelle SET zeilen=? WHERE id=?", (n, qid))
            zaehler[register] = zaehler.get(register, 0) + n
    k_fehler += korrektur.offene(korrekturen)
    if k_fehler:
        raise SystemExit("Berichtigungen passen nicht zur Tabelle:\n  " + "\n  ".join(k_fehler))
    con.execute("INSERT OR REPLACE INTO einstellung(name, wert) VALUES ('kennungen', ?)",
                ("1" if zuordnung["allgemein"].get("kennungen") else "0"))
    con.execute("INSERT OR REPLACE INTO einstellung(name, wert) VALUES ('quellentitel', ?)",
                (json.dumps({f"{Path(reg.get('datei') or '').name}|{reg['blatt']}": reg["quelle"]
                             for reg in zuordnung["register"].values() if reg.get("quelle")}, ensure_ascii=False),))
    con.execute("INSERT OR REPLACE INTO einstellung(name, wert) VALUES ('vornamen', ?)",
                (json.dumps(zuordnung["allgemein"].get("vornamen") or {}, ensure_ascii=False),))
    con.commit()
    return zaehler
