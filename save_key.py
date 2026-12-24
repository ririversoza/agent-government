"""Save your OpenAI key in the Mac keychain. The key is not shown, and it is never written to a file.

The keychain's own prompt cuts keys off after 128 characters, and OpenAI's are longer, so this asks for it instead."""
import getpass
import re
import subprocess
import sys

from town.luna import KEYCHAIN_NAME


def save(key: str, name: str = KEYCHAIN_NAME) -> str:
    """Returns what went wrong, or nothing. The key goes in through a pipe, so it never shows in the list of running programs."""
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{20,500}", key) or key.count("sk-proj-") > 1:
        return "That does not look like one whole OpenAI key, so nothing was saved."
    order = f'add-generic-password -U -a "{getpass.getuser()}" -s {name} -w {key}\n'
    subprocess.run(["/usr/bin/security", "-i"], input=order, text=True, capture_output=True, check=False)
    found = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", name, "-w"], capture_output=True, text=True, check=False)
    return "" if found.stdout.strip() == key else "The keychain did not keep the whole key."


if __name__ == "__main__":
    if sys.platform != "darwin":
        sys.exit("This only works on a Mac.")
    problem = save(getpass.getpass("Paste your OpenAI key and press Return (it will not show): ").strip())
    sys.exit(problem or print("Saved."))
