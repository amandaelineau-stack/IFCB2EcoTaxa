r"""Create an IFCB project with the NOC folder layout (step 1 of the app).

    python scripts/create_project.py <parent folder> --serial 225 --cruise-id ce26008 --name ar7e --mode discrete

<parent folder> is the folder that holds the projects, not the project itself: with Y:\ the project is
Y:\ifcb_sn225_ce26008_ar7e_discrete (the sampling mode ends the name: a cruise with both modes is two projects).
Example: python scripts/create_project.py Y:\ --serial 225 --cruise-id ce26008 --name ar7e --mode discrete

Creates <parent folder>/ifcb_sn225_ce26008_ar7e_discrete/ with its numbered folders (01_raw/ ... 07_bodc/, log/) and
project.json, which holds the sampling mode (--mode continuous, the default, or discrete; one mode per project).
If the project already exists, only its missing folders are created (and its mode set when --mode is given):
nothing else that is already there is changed. Then copy the day folders (DYYYYMMDD) of the IFCB into 01_raw/.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import project


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", help="folder that holds the projects (not the project itself), e.g. Y:\\: "
                        "the project is made inside it, as Y:\\ifcb_sn225_ce26008_ar7e")
    parser.add_argument("--serial", required=True, help="IFCB serial number, e.g. 225")
    parser.add_argument("--cruise-id", required=True, help="e.g. ce26008")
    parser.add_argument("--name", required=True, help="cruise name, e.g. ar7e")
    parser.add_argument("--mode", choices=project.SAMPLING_MODES,
                        help="sampling: continuous (underway intake, in situ) or discrete (Niskin bottles, nets); "
                             "one mode per project. Default for a new project: continuous")
    parser.add_argument("--process-operator", metavar="FULL_NAME",
                        help="who processes the data with this pipeline (process_operator of the EcoTaxa tables)")
    args = parser.parse_args()

    try:
        name = project.project_name(args.serial, args.cruise_id, args.name, args.mode or "continuous")
        older = project.project_name(args.serial, args.cruise_id, args.name)  # a project made before the mode in the name
    except ValueError as e:
        sys.exit(str(e))
    parent = os.path.abspath(args.parent)
    root = os.path.join(parent, name)
    # only a project of this pipeline (01_raw/): an older folder of the same name, made by hand (raw/, A16N vs a16n on
    # Windows), is not changed
    if not os.path.isdir(root) and os.path.isdir(os.path.join(parent, older, project.RAW)):
        root = os.path.join(parent, older)
    if os.path.isdir(root):
        created = project.create_missing_dirs(root)
        if args.mode:
            project.set_sampling_mode(root, args.mode)
        print(f"{root} already exists: " + (f"created the missing folders {', '.join(created)}." if created
                                             else "it has every folder, nothing changed."))
    else:
        try:
            project.create_project(parent, name, args.mode or "continuous")
        except (FileNotFoundError, FileExistsError) as e:
            sys.exit(str(e))
        print(f"Created {root} (sampling: {project.sampling_mode(root)})")
    if args.process_operator:
        project.set_setting(root, "process_operator", args.process_operator.strip())
    print(f"Next: copy the day folders (DYYYYMMDD) of the IFCB into {os.path.join(root, project.RAW)}, "
          f"then python scripts/project_status.py {root}")


if __name__ == "__main__":
    main()
