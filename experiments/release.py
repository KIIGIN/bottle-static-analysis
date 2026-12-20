"""Extract only tracked inputs from the pinned release, not the working tree."""
import io
import subprocess
import tarfile

from analysis.__main__ import RELEASE


def extract_release(directory):
    archive = subprocess.check_output(
        ["git", "archive", "--format=tar", RELEASE, "bottle.py", "test", ".coveragerc"]
    )
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        files.extractall(directory, filter="data")
    return (directory / "bottle.py").read_text(encoding="utf-8")
