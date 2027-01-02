"""What the browser version of the app opens in a command window to change the wheel: `real_link.py`, as administrator, with a person at the keyboard.

Started by its path, because Windows gives a program opened as administrator another working folder.
"""
from pathlib import Path
import sys


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent
    sys.path[:] = [str(here.parent)] + [p for p in sys.path if p and Path(p).resolve() != here]  # our settings.py isn't for everyone
    from openvelocity import real_link

    print("OpenVelocity: changing the wheel's firmware\n")
    code = real_link.main(argv)
    input("\nPress Enter to close this window. " if code == 0 else "\nNothing more will happen. Press Enter to close this window. ")
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
