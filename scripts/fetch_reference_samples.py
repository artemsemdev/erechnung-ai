"""Download and verify the official FeRD hybrid fixture for the pilot baseline."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile

RELEASE = "Beispiele_Bereitstellung_ZF_2_5_2_22_09_2026"
URL = f"https://awv-git.de/outreach/examples/-/releases/{RELEASE}/downloads/beispiele"
MEMBER = "EN_16931/E05_Einfach/E05_01_Einfach_fx.pdf"
ARCHIVE_SIZE = 5_865_776
ARCHIVE_SHA256 = "2471cb1177f371cf54d0479f12c1d6df4afcee58f5a52eaa1d52e5eea04689f4"
PDF_SHA256 = "104dfd2bd816d1397411278bf7443b51c20828bb9983256ce39a6b05607a293a"
DESTINATION = Path(__file__).resolve().parents[1] / "samples/downloaded/ferd-2.5.2.pdf"


def main() -> None:
    if (
        DESTINATION.is_file()
        and sha256(DESTINATION.read_bytes()).hexdigest() == PDF_SHA256
    ):
        print(f"Verified {DESTINATION.name}")
        return

    with urlopen(URL, timeout=30) as response:
        payload = response.read(ARCHIVE_SIZE + 1)
    if len(payload) != ARCHIVE_SIZE or sha256(payload).hexdigest() != ARCHIVE_SHA256:
        raise SystemExit("FeRD archive does not match the pinned release.")

    with ZipFile(BytesIO(payload)) as archive:
        pdf = archive.read(MEMBER)
    if sha256(pdf).hexdigest() != PDF_SHA256:
        raise SystemExit("FeRD invoice does not match the expected SHA-256.")

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=DESTINATION.parent, delete_on_close=False) as output:
        output.write(pdf)
        output.close()
        Path(output.name).replace(DESTINATION)
    print(f"Verified {DESTINATION.name}")


if __name__ == "__main__":
    main()
