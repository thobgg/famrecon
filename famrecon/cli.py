"""Kommandozeile: famrecon <befehl> ..."""
import argparse
import sys

from . import __version__, buch, db, gedcom, katalog, kern, lesen, messen, nummern, pruefe, simulation, urteile, vergleich, verknuepfen, zuordnung
from .i18n import _


def cmd_spalten(args):
    """Blaetter und Ueberschriften einer Tabelle zeigen."""
    for blatt, zeilen, kopf in lesen.blaetter(args.datei):
        print(_("Blatt '{blatt}': {zeilen} Zeilen").format(blatt=blatt, zeilen=zeilen))
        for buchstabe, titel in kopf:
            print(f"  {buchstabe:>3}  {titel}")


def cmd_zuordnung(args):
    """Spaltenzuordnung vorschlagen und als TOML ausgeben."""
    blaetter = [b for d in args.dateien for b in zuordnung.vorschlagen(d)]
    if not blaetter:
        sys.exit(_("Kein Blatt der Zuordnung in den Dateien gefunden."))
    text = zuordnung.toml_text(", ".join(args.dateien), blaetter, mit_datei=len(args.dateien) > 1)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text)
        for blatt, register, zu, _lw, *_rest in blaetter:
            n = sum(1 for _, s in zu if s["feld"])
            print(f"{register:8} {blatt!r}: {n}/{len(zu)} " + _("Spalten zugeordnet"))
        print(f"-> {args.out}")
    else:
        print(text, end="")


def cmd_bau(args):
    """Tabellen nach Zuordnung einlesen und die Normalform bauen (ohne Verknuepfen)."""
    z = lesen.zuordnung_laden(args.zuordnung)
    for register, feld in lesen.unbekannte_felder(z):
        print(_("Warnung: Feld '{feld}' in [register.{register}] kennt der Katalog nicht.").format(feld=feld, register=register), file=sys.stderr)
    con = db.oeffnen(args.db)
    from . import korrektur
    zaehler = lesen.einlesen(con, z, args.dateien, korrektur.laden(args.korrekturen) if args.korrekturen else None)
    if not zaehler:
        sys.exit(_("Kein Blatt der Zuordnung in den Dateien gefunden."))
    for register, n in zaehler.items():
        print(f"{register:8} {n:>7} " + _("Eintraege"))
    k = con.execute("SELECT stand, COUNT(*) FROM korrektur GROUP BY stand").fetchall()
    if k:
        print(_("Berichtigte Zellen:") + " " + ", ".join(f"{n} {s}" for s, n in k))
    personen = kern.personen_bauen(con)
    print(_("Personen in Normalform:") + " " + ", ".join(f"{r} {n}" for r, n in personen.items()))
    print(f"-> {args.db}")


def cmd_stand(args):
    """Was in der Projektdatei steht: Eintraege, Nennungen, Marker."""
    con = db.oeffnen(args.db)
    for r in con.execute("SELECT register, COUNT(*) n, MIN(jahr) von, MAX(jahr) bis "
                         "FROM eintrag GROUP BY register ORDER BY register"):
        print(f"{r['register']:8} {r['n']:>7} " + _("Eintraege") + f"  {r['von']}–{r['bis']}")
    q = con.execute("SELECT COUNT(*) FROM eintrag WHERE jahr IS NULL").fetchone()[0]
    if q:
        print(_("ohne Jahr: {n}").format(n=q))
    r = con.execute("SELECT COUNT(*) n, SUM(unbekannt) nn, SUM(unsicher) u, SUM(verstorben) v, SUM(totgeburt) t, "
                    "SUM(geschlecht IS NULL) og FROM person").fetchone()
    if r["n"]:
        print(_("Personen: {n}, davon Name unbekannt {nn}, unsicher {u}, als verstorben genannt {v}, Totgeburt {t}, ohne Geschlecht {og}")
              .format(n=r["n"], nn=r["nn"], u=r["u"], v=r["v"], t=r["t"], og=r["og"]))


def cmd_verknuepfen(args):
    """Personen und Familien bilden; --kennungen nutzt das Feld ref als Vorgabe."""
    con = db.oeffnen(args.db)
    verknuepfen.verknuepfen(con, kennungen=True if args.kennungen else None)
    st = verknuepfen.statistik(con)
    print(_("{personen} Personen in Eintraegen -> {identitaeten} Identitaeten, {familien} Familien ({familien_mit_kindern} mit Kindern, {kinder} Kinder)").format(**st))
    print(_("Zuordnungen:") + " " + ", ".join(f"{k} {v}" for k, v in st["stufen"].items()))


def cmd_stichprobe(args):
    """Stichprobe in Kopien der Registertabellen: Zeilen je Familie farbig, Spalten fuer das Urteil."""
    from . import stichprobe
    st = stichprobe.bauen(db.oeffnen(args.db), args.quelle, args.out, args.zufall, args.schwer, args.saat)
    print(f"{st['familien']} Familien ({', '.join(f'{k} {v}' for k, v in st['arten'].items())}), {st['zeilen']} Zeilen und {st['kandidaten']} Kandidaten zum Prüfen in {st['dateien']} Tabellen, gezogen aus {st['grundgesamtheit']} Familien mit mindestens zwei Zeilen -> {st['ziel']}")


def cmd_stichprobe_auswerten(args):
    """Ausgefuellte Stichprobe auswerten: Fehlerquote der Zuordnung."""
    from . import stichprobe
    stichprobe.bericht(args.ordner)
    if args.uebernehmen:
        if not args.db:
            sys.exit("--uebernehmen braucht --db")
        con = db.oeffnen(args.db)
        gesp, rest = stichprobe.uebernehmen(con, args.ordner)
        print(f"\n{len(gesp)} Entscheidungen gespeichert; sie gelten beim nächsten famrecon verknuepfen.")
        if rest:
            print("Falsch zugeordnet, Ursache offen (in der Prüfliste klären):")
            for f, o in rest:
                print(f"  {f}: {o[0]} · {o[1]}: Zeile {o[2]}")


def cmd_ausschluesse(args):
    """Wie oft jede Ausschlussregel im letzten Lauf gegriffen hat."""
    verknuepfen.ausschluesse_zeigen(db.oeffnen(args.db))


def cmd_familien(args):
    """Familien mit Kindern zeigen."""
    verknuepfen.familien_zeigen(db.oeffnen(args.db), args.limit)


def cmd_pruefliste(args):
    """Offene Faelle zeigen (--alle: auch 'wahrscheinlich')."""
    verknuepfen.pruefliste_zeigen(db.oeffnen(args.db), "alle" if args.alle else None)


def cmd_simuliere(args):
    """Aus einer GEDCOM die drei Register erzeugen, mit versteckten Kennungen zum Messen."""
    zaehler, n_i, n_f = simulation.simulieren(args.ged, args.out, args.rauschen, args.saat)
    print(f"{n_i} Personen, {n_f} Familien -> " + ", ".join(f"{k} {v}" for k, v in zaehler.items()) + f" -> {args.out}")


def cmd_messen(args):
    """Verknuepfung gegen die Kennungen der Simulation messen."""
    messen.bericht(db.oeffnen(args.db), args.zeigen)


def cmd_gedcom(args):
    """GEDCOM 5.5.1 schreiben."""
    from pathlib import Path
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    st = gedcom.schreiben(db.oeffnen(args.db), args.out, gedcom.berufe_laden(args.berufe) if args.berufe else None)
    print(_("{indi} Personen, {fam} Familien, {sour} Quellen, {zeilen} Zeilen -> {out}").format(out=args.out, **st))
    if st["ohne_leitform"]:
        print(_("Berufe ohne Leitform (stehen wie gelesen als Beruf): {n}").format(n=len(st["ohne_leitform"])))
        for w in st["ohne_leitform"][:20]:
            print("  " + w)


def cmd_pruefe(args):
    """GEDCOM gegen die Eintraege abgleichen: ist jede Zeile angekommen?"""
    sys.exit(pruefe.main(db.oeffnen(args.db), args.ged, args.woerter))


def cmd_nummern(args):
    """Feste Nummern: den Stand festhalten, als Textdatei schreiben oder aus ihr uebernehmen."""
    con = db.oeffnen(args.db)
    if args.lesen:
        print(_("{n} Zeilen <- {datei}").format(n=nummern.tabelle_lesen(con, args.lesen), datei=args.lesen))
    else:
        p, f = nummern.merken(con)
        print(_("Nummern festgehalten: {p} Personen, {f} Familien").format(p=p, f=f))
    if args.schreiben:
        print(_("{n} Zeilen -> {datei}").format(n=nummern.tabelle_schreiben(con, args.schreiben), datei=args.schreiben))


def cmd_urteile(args):
    """Pruefliste als Tabelle schreiben oder Urteile daraus als Entscheidungen einlesen."""
    con = db.oeffnen(args.db)
    if args.schreiben:
        n = urteile.tabelle_schreiben(con, args.schreiben, args.alle)
        print(_("{n} Fälle -> {datei}").format(n=n, datei=args.schreiben))
    if args.lesen:
        st = urteile.tabelle_lesen(con, args.lesen)
        print(_("Urteile: {g} gleich, {n} neu, {z} zurückgenommen, {u} übergangen").format(g=st["gleich"], n=st["neu"], z=st["zurueck"], u=st["uebergangen"]))
        for f in st["fehler"]:
            print("  !", f)
        if st["gleich"] or st["neu"] or st["zurueck"]:
            print(_("Jetzt neu verknüpfen: famrecon verknuepfen {db}").format(db=args.db))


def cmd_buch(args):
    """Website im Stil eines Ortsfamilienbuchs aus der Projektdatei schreiben (statische HTML-Seiten)."""
    import pathlib
    con = db.oeffnen(args.db)
    projekt = pathlib.Path(args.db).resolve().parent.name
    st = buch.bauen(con, args.out, args.konfig, args.ged, projekt)
    print(_("{f} Familien, {p} Personen, {s} Seiten, {u} Prüffälle -> {o}").format(f=st["familien"], p=st["personen"], s=st["seiten"], u=st["prueffaelle"], o=st["ordner"]))


def cmd_vergleiche(args):
    """Rekonstitution gegen eine Referenz-GEDCOM messen; Abweichungen als Text oder xlsx."""
    con = db.oeffnen(args.db)
    v = vergleich.vergleichen(con, args.referenz, args.ab or 0, "inhalt" if args.inhalt else "fundstelle")
    print(vergleich.bericht(v, args.zeigen))
    if args.xlsx:
        n = vergleich.tabelle(v, args.xlsx)
        print(_("{n} Abweichungen -> {datei}").format(n=n, datei=args.xlsx))


def cmd_start(args):
    """Oberflaeche im Browser starten."""
    from .web import server
    server.start(args.port, args.daten, not args.kein_browser)


def cmd_personen(args):
    """Nennungen in Normalform zeigen oder als CSV schreiben."""
    con = db.oeffnen(args.db)
    if args.csv:
        n = kern.normalisierungen_csv(con, args.csv)
        print(_("{n} Nennungen -> {datei}").format(n=n, datei=args.csv))
        return
    kern.zeigen(con, args.register, args.limit)


def main(argv=None):
    p = argparse.ArgumentParser(prog="famrecon",
                                description=_("Familien aus Tauf-, Ehe- und Sterberegistern in Tabellenform."))
    p.add_argument("--version", action="version", version=f"famrecon {__version__}")
    sub = p.add_subparsers(dest="befehl", required=True)

    s = sub.add_parser("spalten", help=_("Blaetter und Ueberschriften einer Tabelle zeigen"))
    s.add_argument("datei")
    s.set_defaults(fn=cmd_spalten)

    s = sub.add_parser("zuordnung", help=_("Spaltenzuordnung aus Ueberschriften und Beispielwerten vorschlagen"))
    s.add_argument("dateien", nargs="+")
    s.add_argument("-o", "--out", help="TOML-Datei schreiben statt auf stdout")
    s.set_defaults(fn=cmd_zuordnung)

    s = sub.add_parser("bau", help=_("Tabellen nach Zuordnung in die Projektdatei einlesen"))
    s.add_argument("zuordnung", help=_("TOML mit der Spaltenzuordnung"))
    s.add_argument("dateien", nargs="+", help="xlsx-Dateien")
    s.add_argument("-o", "--db", default="daten/projekt.db")
    s.add_argument("--korrekturen", help=_("Berichtigungen einzelner Zellen (TSV: eintrag_schluessel, aktion, wo, alt, neu, quelle)"))
    s.set_defaults(fn=cmd_bau)

    s = sub.add_parser("personen", help=_("Personen in Normalform zeigen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--register", choices=["taufe", "ehe", "tod"])
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--csv", help=_("alle Nennungen mit Normalform und Zuordnung als CSV schreiben"))
    s.set_defaults(fn=cmd_personen)

    s = sub.add_parser("verknuepfen", help=_("Personen und Familien aus den Eintraegen bilden"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--kennungen", action="store_true", help=_("Kennungen (Feld ref) als Vorgabe: gleiche Kennung ist dieselbe Person"))
    s.set_defaults(fn=cmd_verknuepfen)

    s = sub.add_parser("stichprobe", help=_("Stichprobe zur Pruefung in Kopien der Registertabellen"))
    s.add_argument("db")
    s.add_argument("--quelle", required=True, help="Ordner mit den Originaltabellen")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--zufall", type=int, default=20)
    s.add_argument("--schwer", type=int, default=10)
    s.add_argument("--saat", type=int, default=20261012)
    s.set_defaults(fn=cmd_stichprobe)

    s = sub.add_parser("stichprobe-auswerten", help=_("Ausgefuellte Stichprobe auswerten"))
    s.add_argument("ordner")
    s.add_argument("--db", help="Projektdatei, fuer --uebernehmen")
    s.add_argument("--uebernehmen", action="store_true", help="eindeutige Antworten als Entscheidungen speichern")
    s.set_defaults(fn=cmd_stichprobe_auswerten)

    s = sub.add_parser("ausschluesse", help=_("Wie oft jede Ausschlussregel im letzten Lauf gegriffen hat"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.set_defaults(fn=cmd_ausschluesse)

    s = sub.add_parser("familien", help=_("Familien mit Kindern zeigen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--limit", type=int, default=200)
    s.set_defaults(fn=cmd_familien)

    s = sub.add_parser("pruefliste", help=_("Unsichere Zuordnungen zeigen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--alle", action="store_true", help="auch 'wahrscheinlich'")
    s.set_defaults(fn=cmd_pruefliste)

    s = sub.add_parser("simuliere", help=_("Aus einer GEDCOM die drei Register erzeugen (Wahrheit zum Messen)"))
    s.add_argument("ged")
    s.add_argument("-o", "--out", default="daten/register.xlsx")
    s.add_argument("--rauschen", type=float, default=0.0, help="0..1: Vornamenvarianten, Luecken, Endungen")
    s.add_argument("--saat", type=int, default=1)
    s.set_defaults(fn=cmd_simuliere)

    s = sub.add_parser("messen", help=_("Verknuepfung gegen die Ref-Spalten messen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--zeigen", type=int, default=10)
    s.set_defaults(fn=cmd_messen)

    s = sub.add_parser("gedcom", help=_("GEDCOM 5.5.1 schreiben"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("-o", "--out", default="ausgabe/projekt.ged")
    s.add_argument("--berufe", help=_("Leitformen der Berufe (TSV: wortlaut, beruf; mehrere mit \" | \", leer = kein Beruf)"))
    s.set_defaults(fn=cmd_gedcom)

    s = sub.add_parser("pruefe", help=_("GEDCOM gegen die Eintraege abgleichen: jede Zeile angekommen?"))
    s.add_argument("db")
    s.add_argument("ged")
    s.add_argument("--woerter", metavar="DATEI", help=_("jede Zelle mit Woertern, die in der GEDCOM nicht ankommen, als Tabelle"))
    s.set_defaults(fn=cmd_pruefe)

    s = sub.add_parser("vergleiche", help=_("Rekonstitution gegen eine Referenz-GEDCOM (geprueftes Familienbuch) messen"))
    s.add_argument("db")
    s.add_argument("referenz", help="GEDCOM mit Fundstellen (PAGE) an den Ereignissen")
    s.add_argument("--ab", type=int, help=_("nur Eintraege ab diesem Jahr"))
    s.add_argument("--inhalt", action="store_true", help=_("ueber Name und Jahr koppeln statt ueber Fundstellen"))
    s.add_argument("--xlsx", help=_("Abweichungen als Tabelle schreiben"))
    s.add_argument("--zeigen", type=int, default=10)
    s.set_defaults(fn=cmd_vergleiche)

    s = sub.add_parser("buch", help=_("Website im Stil eines Ortsfamilienbuchs schreiben (statisch)"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("-o", "--out", default="daten/buch", help=_("Zielordner"))
    s.add_argument("--konfig", help="buch.toml mit Titel, Einleitung, Impressum")
    s.add_argument("--ged", help=_("GEDCOM zum Herunterladen beilegen"))
    s.set_defaults(fn=cmd_buch)

    s = sub.add_parser("nummern", help=_("Feste Nummern von Personen und Familien festhalten, als Textdatei schreiben / daraus uebernehmen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--schreiben", metavar="TSV", help=_("Stand als Textdatei schreiben"))
    s.add_argument("--lesen", metavar="TSV", help=_("Stand aus der Textdatei uebernehmen (vor dem Verknuepfen)"))
    s.set_defaults(fn=cmd_nummern)

    s = sub.add_parser("urteile", help=_("Pruefliste als Tabelle (xlsx) schreiben / Urteile daraus einlesen"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.add_argument("--schreiben", metavar="XLSX", help=_("Pruefliste als Tabelle schreiben"))
    s.add_argument("--lesen", metavar="XLSX", help=_("Urteile aus der Tabelle als Entscheidungen speichern"))
    s.add_argument("--alle", action="store_true", help="auch 'wahrscheinlich'")
    s.set_defaults(fn=cmd_urteile)

    s = sub.add_parser("start", help=_("Oberflaeche im Browser starten"))
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--daten", default=None, help="Projektordner; sonst daten/ neben famrecon")
    s.add_argument("--kein-browser", action="store_true")
    s.set_defaults(fn=cmd_start)

    s = sub.add_parser("stand", help=_("Was in der Projektdatei steht"))
    s.add_argument("db", nargs="?", default="daten/projekt.db")
    s.set_defaults(fn=cmd_stand)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
