"""Select an IOL archive from local, appropriately licensed media."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

NAME = "iol-xe-17-18-02.tar.gz"
SWITCH = "ioll2-xe-17-18-02.tar.gz"


def from_iso(stream, dest, name):
    # libarchive handles ISO9660, Rock Ridge and Joliet. Only stdout is used.
    if not shutil.which("bsdtar"):
        raise RuntimeError("Install libarchive (Arch) or libarchive-tools (Debian) for bsdtar.")
    with subprocess.Popen(["bsdtar", "-xOf", "-", "*/" + name],
                          stdin=subprocess.PIPE, stdout=dest) as proc:
        try:
            with proc.stdin:
                shutil.copyfileobj(stream, proc.stdin, 1024 * 1024)
        except BrokenPipeError:
            pass
        if proc.wait():
            raise RuntimeError(f"Cannot read {name} from ISO. Check the FCS release or pass the matching tar.gz directly.")


def validate(path):
    with tarfile.open(path, "r:gz") as tar:
        entry = tar.getmember("manifest.json")
        if not entry.isfile() or entry.size > 4 * 1024 * 1024:
            raise ValueError("Unexpected container manifest")
        manifest = json.load(tar.extractfile(entry))
        if not isinstance(manifest, list) or len(manifest) != 1:
            raise ValueError("Expected a single Docker image")
        layers = manifest[0]["Layers"]
        if not layers or not all(x.startswith("blobs/sha256/") and tar.getmember(x).isfile()
                                 for x in layers):
            raise ValueError("Invalid or missing IOL image layers")


def stage(source, state, name=NAME):
    if name not in (NAME, SWITCH):
        raise ValueError("Unsupported IOL archive")
    if state.is_symlink():
        raise RuntimeError("Refusing a symlink at .vm")
    state.mkdir(mode=0o700, exist_ok=True)
    source = source.expanduser().resolve(strict=True)
    print("Reading local media for", name, flush=True)
    try:
        with tempfile.TemporaryDirectory(dir=state) as td:
            tmp = Path(td) / name
            with tmp.open("wb") as out:
                if source.name == name:
                    with source.open("rb") as f:
                        shutil.copyfileobj(f, out)
                elif source.suffix.lower() == ".iso":
                    with source.open("rb") as f:
                        from_iso(f, out, name)
                elif source.suffix.lower() == ".zip":
                    with zipfile.ZipFile(source) as z:
                        files = [m for m in z.infolist() if not m.is_dir()
                                 and not m.filename.startswith("__MACOSX/")
                                 and m.filename.lower().endswith(".iso")]
                        if len(files) != 1:
                            raise ValueError("Expected one FCS ISO file in the ZIP")
                        with z.open(files[0]) as f:
                            from_iso(f, out, name)
                else:
                    raise ValueError(f"Use the April 2026 FCS ZIP, its ISO, or {name}")
            validate(tmp)
            os.replace(tmp, state / name)
    except (zipfile.BadZipFile, tarfile.TarError, KeyError, ValueError, TypeError) as exc:
        raise RuntimeError(f"Cannot import the IOL archive: {exc}") from exc
    print("IOL archive staged privately in .vm. The original file is unchanged.", flush=True)
