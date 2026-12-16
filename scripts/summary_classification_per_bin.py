"""Summary Classification per bin, from EcoTaxa (read only; the EcoTaxa statistics page of the app does the same).

    python scripts/summary_classification_per_bin.py --who Clayton -o summary.xlsx
    python scripts/summary_classification_per_bin.py --projects 24184 20688 20687 -o summary.csv

One row per bin (EcoTaxa sample): Sample, Cruise (the EcoTaxa project), Concentration_factor (sample column
concentration_factor), Latitude, Longitude, then one column per taxon (EcoTaxa display name) = the number of
VALIDATED images of that taxon in the bin; dubious, predicted and not classified images are left out.
Uses the EcoTaxa token of this computer (Documents/.R/ecotaxa/token): log in once in the app, or with --login.
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import ecotaxa_api as api
import project


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--projects", nargs="+", type=int, metavar="ID", help="EcoTaxa project ids")
    parser.add_argument("--who", help="every IFCB project with this text in its contact or managers, e.g. Clayton")
    parser.add_argument("-o", "--output", default="summary_classification_per_bin.xlsx", help=".xlsx or .csv")
    parser.add_argument("--login", metavar="EMAIL", help="log in to EcoTaxa first (the password is asked)")
    args = parser.parse_args()
    if not args.projects and not args.who:
        parser.error("give --projects or --who")
    token = api.login(args.login, getpass.getpass("EcoTaxa password: ")) if args.login else api.read_token()
    if not token:
        sys.exit("No EcoTaxa token on this computer: run again with --login <your EcoTaxa e-mail>.")
    try:
        every = api.projects(token)
        if args.projects:
            title = {p["projid"]: p["title"] for p in every}
            unknown = [p for p in args.projects if p not in title]
            if unknown:
                sys.exit(f"Not an IFCB project this account sees: {', '.join(map(str, unknown))}")
            chosen = {p: title[p] for p in args.projects}
        else:
            who = args.who.lower()
            chosen = {p["projid"]: p["title"] for p in every if who in (p["contact"] + " " + p["managers"]).lower()}
            if not chosen:
                sys.exit(f"No IFCB project with {args.who!r} as contact or manager.")
        print(f"{len(chosen)} project(s): " + ", ".join(f"{t} ({p})" for p, t in chosen.items()))
        with project.waiting("Reading the validated images in EcoTaxa: about 15 s per project of 250 bins…"):
            rows, columns = api.summary_per_bin(token, chosen, project.printer("  EcoTaxa", unit="bins read"))
    except api.NotLoggedIn:
        sys.exit("\nThe EcoTaxa token has expired: run again with --login <your EcoTaxa e-mail>.")
    taxa = columns[len(api.SUMMARY_COLUMNS):]
    print(f"{len(rows)} bins, {len(taxa)} taxa, {sum(r[t] for r in rows for t in taxa):,} validated images")
    print("Written:", os.path.abspath(api.write_summary(rows, columns, args.output)))


if __name__ == "__main__":
    main()
