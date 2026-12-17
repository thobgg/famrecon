"""Berichtigungen einzelner Zellen: die Tabelle des Autors bleibt, wie sie ist; was er oder ein Pruefer als falsch
erkannt hat, steht als Daten daneben und wird beim Einlesen angewandt.

    famrecon bau zuordnung.toml datei.xlsx ... --korrekturen korrekturen.tsv

Die Datei hat dieselbe Form wie die Korrekturdatei eines Familienbuchs (Tabulator-getrennt, erste Zeile Ueberschrift,
Zeilen mit # sind Kommentar):

    eintrag_schluessel <Tab> aktion <Tab> wo <Tab> alt <Tab> neu <Tab> quelle

    eintrag_schluessel   "Blatt:Zeilennummer", oder "Blatt:Ueberschrift=Wert" mit einer Spalte, die die Zeile eindeutig
                         nennt ("Tote:ID=1217"); gibt es das Blatt in zwei Dateien, davor "Datei|"
    aktion               ersetze
    wo                   Spaltenbuchstabe ("J") oder Ueberschrift ("Tauf-Datum")
    alt                  was heute in der Zelle steht (Datum als JJJJ-MM-TT; leer = Zelle leer)
    neu                  was dort stehen soll (leer = Zelle leeren)
    quelle               woher die Berichtigung stammt

Steht in der Zelle weder `alt` noch `neu`, bricht das Einlesen ab: die Tabelle hat sich geaendert, die Zeile der Datei
passt nicht mehr. Steht dort schon `neu`, hat der Autor selbst berichtigt; das wird gemeldet, die Zeile kann weg.
Jede angewandte Berichtigung steht in der Tabelle `korrektur` der Projektdatei und im Bericht von `famrecon pruefe`."""
import csv
import re

from openpyxl.utils import column_index_from_string

from .i18n import _

SPALTEN = ("eintrag_schluessel", "aktion", "wo", "alt", "neu", "quelle")


def _text(x):
    return re.sub(r"\s+", " ", str(x)).strip() if x is not None else ""


def laden(pfad):
    """-> [dict] der Datei, jede mit ihrer Zeilennummer `nr` (fuer Meldungen)."""
    out = []
    with open(pfad, encoding="utf-8", newline="") as f:
        for nr, z in enumerate(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE), start=1):
            if not z or not "".join(z).strip() or z[0].lstrip().startswith("#") or z[0].strip() == "eintrag_schluessel":
                continue
            k = dict(zip(SPALTEN, (_text(x) for x in (z + [""] * len(SPALTEN))[:len(SPALTEN)])), nr=nr)
            ort, _g, k["zeile"] = k["eintrag_schluessel"].rpartition(":")
            k["datei"], _g, k["blatt"] = ort.rpartition("|")
            k["spalte"] = k["wo"]
            if k["aktion"] != "ersetze" or not k["blatt"] or not k["zeile"] or not k["spalte"]:
                raise SystemExit(_("{datei}, Zeile {nr}: erwartet 'Blatt:Zeile', Aktion 'ersetze' und die Spalte").format(datei=pfad, nr=nr))
            out.append(k)
    return out


def _spalte(name, kopf):
    """Spaltennummer (1 = A) zu Ueberschrift oder Buchstabe; None, wenn es sie nicht eindeutig gibt."""
    treffer = [i for i, t in enumerate(kopf, start=1) if _text(t) == name]
    if len(treffer) == 1:
        return treffer[0]
    if not treffer and re.fullmatch(r"[A-Za-z]{1,3}", name):
        return column_index_from_string(name.upper())
    return None


def fuer_blatt(korrekturen, datei, blatt, kopf, zeilen, bereinigen):
    """Die Berichtigungen dieses Blatts, aufgeloest: -> ({zeilennr: [(spalte, k)]}, [fehler]).
    `zeilen`: [(zeilennr, reihe)] des Blatts; `bereinigen(zelle)` -> Vergleichswert."""
    plan, fehler = {}, []
    for k in korrekturen:
        if k["blatt"] != blatt or (k["datei"] and k["datei"] != datei) or k.get("blatt_gefunden") == "angewandt":
            continue
        wo = f"Korrektur Zeile {k['nr']}"
        sp = _spalte(k["spalte"], kopf)
        if sp is None:
            fehler.append(f"{wo}: Spalte '{k['spalte']}' gibt es in {datei} / {blatt} nicht (oder mehrfach)")
            continue
        if k["zeile"].isdigit():
            nrn = [int(k["zeile"])] if any(n == int(k["zeile"]) for n, _r in zeilen) else []
        else:
            titel, _g, wert = k["zeile"].partition("=")
            asp = _spalte(titel.strip(), kopf)
            if asp is None:
                fehler.append(f"{wo}: Spalte '{titel.strip()}' (fuer die Zeile) gibt es in {datei} / {blatt} nicht (oder mehrfach)")
                continue
            nrn = [n for n, r in zeilen if bereinigen(r[asp - 1] if asp - 1 < len(r) else None) == wert.strip()]
        if len(nrn) != 1:
            fehler.append(f"{wo}: Zeile '{k['zeile']}' in {datei} / {blatt} " + ("nicht gefunden" if not nrn else f"nicht eindeutig ({len(nrn)} Zeilen)"))
            continue
        k["blatt_gefunden"] = "geplant"
        plan.setdefault(nrn[0], []).append((sp, k))
    return plan, fehler


def anwenden(reihe, zeilennr, plan, bereinigen):
    """Die Zeile mit ihren Berichtigungen: -> (reihe, [(spalte, alt, neu, quelle, stand)], [fehler])."""
    if zeilennr not in plan:
        return reihe, [], []
    reihe = list(reihe)
    getan, fehler = [], []
    for sp, k in plan[zeilennr]:
        reihe += [None] * (sp - len(reihe))
        ist = bereinigen(reihe[sp - 1]) or ""
        if ist == k["alt"]:
            reihe[sp - 1] = k["neu"] or None
            getan.append((sp, k["alt"], k["neu"], k["quelle"], "angewandt"))
        elif ist == k["neu"]:
            getan.append((sp, k["alt"], k["neu"], k["quelle"], "steht schon in der Tabelle"))
        else:
            fehler.append(f"Korrektur Zeile {k['nr']}: in Zeile {zeilennr}, Spalte '{k['spalte']}' steht '{ist}', "
                          f"erwartet '{k['alt']}' (oder schon '{k['neu']}')")
            continue
        k["blatt_gefunden"] = "angewandt"
    return tuple(reihe), getan, fehler


def offene(korrekturen):
    """Berichtigungen, deren Blatt in keiner gelesenen Datei vorkam."""
    return [f"Korrektur Zeile {k['nr']}: Blatt '{k['blatt']}'" + (f" in '{k['datei']}'" if k["datei"] else "") + " wurde nicht gelesen"
            for k in korrekturen if not k.get("blatt_gefunden")]
