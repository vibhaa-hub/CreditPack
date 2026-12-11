"""python -m cpa_agents.rules.check_policy [file]: check a policy file before it goes live.
Exit 0 and the version when it can be used; exit 1 and every problem when it cannot."""
import argparse

from .policy import PolicyError, load_policy


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cpa_agents.rules.check_policy",
                                 description="Check a policy file before it goes live.")
    ap.add_argument("file", nargs="?", help="default: CPA_POLICY_FILE, else the shipped policy.yaml")
    a = ap.parse_args(argv)
    try:
        p = load_policy(a.file)
    except PolicyError as e:
        print(e)
        return 1
    print(f"OK: policy version {p.version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
