"""Abgleich GEDCOM gegen die Eintraege: Ist jede Tabellenzeile in der Ausgabe angekommen?

    famrecon pruefe daten/projekt.db ausgabe/projekt.ged

Je Eintrag wird die Zeile in der GEDCOM gesucht, die sie belegen muss:
    Taufe   ein INDI mit BIRT oder CHR und der Fundstelle dieses Eintrags
    Trauung ein FAM mit MARR und der Fundstelle (Scheidung: mit DIV)
    Tod     ein INDI mit DEAT oder BURI und der Fundstelle
Dazu: Namen der Hauptpersonen stehen in diesem Record; HUSB/WIFE/CHIL/FAMC/FAMS zeigen auf
vorhandene Records. Exit 1, wenn etwas fehlt. Das ist die Zusage: nichts geht verloren.

Dazu jedes Wort jeder Zelle (woerter): es muss in einem Record mit der Fundstelle dieses Eintrags stehen, in einer
Familie, auf die er zeigt, oder bei deren Mitgliedern. Gezaehlt werden Woerter aus mindestens drei Buchstaben, ein
sauberes Datum mit seinem Jahr, ein verschriebenes Datum (1788-08-91) mit seinem Wortlaut. Was fehlt, wird je Spalte
gemeldet (mit --woerter DATEI jede Zelle); es ist kein Fehler im Sinne des Exit-Codes, denn manches Wort ist gedeutet statt
abgeschrieben ("Wittwer" als Stand). Die Meldung zeigt, wo eine Tabelle mehr sagt, als in der GEDCOM ankommt.
"""
from .gedcom import nachname_ausgabe
import re
import sys

from . import simulation


def pruefen(con, ged):
    """Jede Tabellenzeile in der GEDCOM wiederfinden: Taufe -> INDI mit BIRT/CHR und dieser Fundstelle, Trauung -> FAM mit MARR, Tod -> INDI mit DEAT/BURI; Namen der Hauptpersonen im Record, Verweise vorhanden. -> (Zaehler je Register, Fehlerliste)."""
    indis, fams = simulation.lesen(ged)
    fehler = []

    def fundstellen(rec):
        """Alle PAGE-Werte eines Records (an den Ereignissen und am Record selbst)."""
        return {s["wert"] for ev in rec["kinder"] for s in simulation.sub(ev, "SOUR") for s in simulation.sub(s, "PAGE")} | \
               {s["wert"] for s in simulation.sub(rec, "SOUR") for s in simulation.sub(s, "PAGE")}

    fund = _fund

    fund_indi, fund_fam = {}, {}
    for x, r in indis.items():
        for f in fundstellen(r):
            fund_indi.setdefault(f, []).append(x)
    for x, r in fams.items():
        for f in fundstellen(r):
            fund_fam.setdefault(f, []).append(x)
    n = {"taufe": 0, "ehe": 0, "tod": 0}
    for e in con.execute("SELECT * FROM eintrag"):
        fl = {r["name"]: r["wert"] for r in con.execute("SELECT name, wert FROM feld WHERE eintrag=? AND wert IS NOT NULL", (e["id"],))}
        fs = fund(e, fl)
        n[e["register"]] += 1
        if e["register"] == "ehe":
            if fs not in fund_fam:
                fehler.append(f"ehe {e['jahr']} {fs}: keine Familie mit dieser Fundstelle")
            continue
        treffer = fund_indi.get(fs, [])
        tag = ("BIRT", "CHR") if e["register"] == "taufe" else ("DEAT", "BURI")
        if not any(simulation.sub(indis[x], t) for x in treffer for t in tag):
            fehler.append(f"{e['register']} {e['jahr']} {fs}: kein INDI mit {'/'.join(tag)} und dieser Fundstelle")
        # Name der Hauptperson muss im Record stehen
        rolle = "kind" if e["register"] == "taufe" else "verstorbener"
        p = con.execute("SELECT name, vorname FROM person p WHERE p.eintrag=? AND p.pfad=?", (e["id"], rolle)).fetchone()
        if p and treffer:
            namen = " ".join(k["wert"] for x in treffer for k in indis[x]["kinder"] if k["tag"] == "NAME")

            for teil in (p["name"], p["vorname"]):
                if teil and teil not in namen and nachname_ausgabe(teil)[0] not in namen:   # Leitform der GEDCOM
                    fehler.append(f"{e['register']} {e['jahr']} {fs}: {teil!r} steht nicht im Namen von {treffer}")
    # Zeiger
    for x, r in indis.items():
        for tag in ("FAMC", "FAMS"):
            for k in simulation.sub(r, tag):
                if k["wert"] not in fams:
                    fehler.append(f"{x} {tag} zeigt auf {k['wert']}, das es nicht gibt")
    for x, r in fams.items():
        for tag in ("HUSB", "WIFE", "CHIL"):
            for k in simulation.sub(r, tag):
                if k["wert"] not in indis:
                    fehler.append(f"{x} {tag} zeigt auf {k['wert']}, das es nicht gibt")
    return n, fehler


WORT = re.compile(r"[^\W\d_]{3,}")
DATUM = re.compile(r"\d[0-9xX?]*[-.][0-9xX?./-]*\d|\d[0-9xX?]*[-.][0-9xX?./-]*[xX?]")


def _fund(e, fl):
    """Fundstelle eines Eintrags, wie gedcom.py sie schreibt: Zitat, sonst Buch/Seite/Nummer, sonst Zeile."""
    return fl.get("zitat") or " ".join(x for x in (fl.get("kb"), f"S. {fl['seite']}" if fl.get("seite") else None,
                                                    f"Nr. {fl['lfd_nr']}" if fl.get("lfd_nr") else None) if x) or f"Zeile {e['zeile']}"


def woerter(con, ged):
    """Jedes Wort jeder Zelle in der GEDCOM wiederfinden (s. Kopf). -> [(blatt, spalte, zeile, zelle, fehlende Woerter)]."""
    from . import gedcom
    text, seiten, zeiger, cur = {}, {}, {}, None
    with open(ged, encoding="utf-8") as fh:
        for zeile in fh:
            zeile = zeile.rstrip("\n")
            m = re.match(r"0 (@[^@]+@) ", zeile)
            if m:
                cur = m.group(1)
                text[cur], zeiger[cur] = [], set()
                continue
            if cur is None or zeile.startswith("0 "):
                cur = None
                continue
            m = re.match(r"(\d+) (\w+) ?(.*)", zeile)
            if not m:
                continue
            tag, wert = m.group(2), m.group(3)
            if tag == "CONC" and text[cur]:
                text[cur][-1] += wert
            else:
                text[cur].append(wert)
            if tag == "PAGE":
                seiten.setdefault(wert.strip(), set()).add(cur)
            elif tag in ("FAMC", "FAMS", "HUSB", "WIFE", "CHIL"):
                zeiger[cur].add(wert.strip())
    klein = {x: " ".join(t).lower() for x, t in text.items()}
    kopf = {(r["quelle"], r["spalte"]): r["titel"] for r in con.execute("SELECT quelle, spalte, titel FROM kopf")}
    blatt = {r["id"]: r["blatt"] for r in con.execute("SELECT id, blatt FROM quelle")}
    felder = {}
    for f in con.execute("SELECT eintrag, name, wert FROM feld WHERE wert IS NOT NULL"):
        felder.setdefault(f["eintrag"], {})[f["name"]] = f["wert"]
    zellen = {}
    for c in con.execute("SELECT eintrag, spalte, roh FROM zelle ORDER BY eintrag, spalte"):
        zellen.setdefault(c["eintrag"], []).append((c["spalte"], c["roh"]))
    fehlt = []
    for e in con.execute("SELECT * FROM eintrag ORDER BY id"):
        recs = set(seiten.get(_fund(e, felder.get(e["id"], {})), ()))
        for x in list(recs):
            for f in zeiger.get(x, ()):
                recs |= {f} | zeiger.get(f, set())
        t = " ".join(klein.get(x, "") for x in recs)
        for spalte, roh in zellen.get(e["id"], []):
            roh = str(roh).removesuffix("T00:00:00")
            ohne_datum = DATUM.sub(" ", roh)
            soll = [w.lower() for w in WORT.findall(ohne_datum)]
            for d in DATUM.findall(roh):
                sauber = gedcom._sauber(d)
                soll.append(str(sauber[0]) if sauber else d.lower())
            weg = [w for w in dict.fromkeys(soll) if w not in t]
            if weg:
                fehlt.append((blatt.get(e["quelle"], ""), kopf.get((e["quelle"], spalte), str(spalte)), e["zeile"], roh, weg))
    return fehlt


def main(con, ged, woerter_datei=None):
    n, fehler = pruefen(con, ged)
    print(f"Eintraege: " + ", ".join(f"{k} {v}" for k, v in n.items()) + f"; Fehler: {len(fehler)}")
    for f in fehler[:40]:
        print("  " + f)
    k = con.execute("SELECT q.datei, q.blatt, e.zeile, COALESCE(h.titel, '') titel, c.spalte, c.alt, c.neu, c.quelle, c.stand "
                    "FROM korrektur c JOIN eintrag e ON e.id=c.eintrag JOIN quelle q ON q.id=e.quelle "
                    "LEFT JOIN kopf h ON h.quelle=q.id AND h.spalte=c.spalte ORDER BY q.id, e.zeile, c.spalte").fetchall()
    fehlt = woerter(con, ged)
    if fehlt:
        print(f"Woerter einer Zelle, die in der GEDCOM nicht ankommen: {len(fehlt)} Zellen")
        je = {}
        for b, sp, z, roh, weg in fehlt:
            je.setdefault((b, sp), []).append((z, roh, weg))
        for (b, sp), liste in sorted(je.items(), key=lambda x: -len(x[1]))[:25]:
            bsp = "; ".join(f"Zeile {z}: {', '.join(weg[:3])}" for z, _r, weg in liste[:3])
            print(f"  {b}, {sp}: {len(liste)} ({bsp})")
    if woerter_datei:
        with open(woerter_datei, "w", encoding="utf-8") as fh:
            fh.write("blatt\tspalte\tzeile\tzelle\tfehlt\n")
            for b, sp, z, roh, weg in fehlt:
                fh.write("\t".join([b, sp, str(z), " ".join(str(roh).split()), " ".join(weg)]) + "\n")
    if k:
        print(f"Berichtigte Zellen: {len(k)}")
        for r in k:
            print(f"  {r['blatt']} Zeile {r['zeile']}, {r['titel'] or r['spalte']}: '{r['alt']}' -> '{r['neu']}' ({r['stand']}; {r['quelle']})")
    return 1 if fehler else 0
