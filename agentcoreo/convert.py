"""Turn an added file into text. Office formats use the converter that ships with macOS."""
from __future__ import annotations

import os
import shutil
import subprocess

OFFICE = {".docx": "docx", ".doc": "doc", ".rtf": "rtf", ".odt": "odt"}


class ConvertError(Exception):
    pass


def to_text(name: str, data: bytes) -> str:
    extension = os.path.splitext(name)[1].lower()
    if extension in OFFICE:
        tool = shutil.which("textutil")
        if tool is None:
            raise ConvertError("Reading %s files needs macOS." % extension)
        try:
            done = subprocess.run(
                [tool, "-convert", "txt", "-format", OFFICE[extension], "-encoding", "UTF-8", "-stdin", "-stdout"],
                input=data, capture_output=True, timeout=120,
            )
        except subprocess.TimeoutExpired:
            raise ConvertError("%s took too long to read." % name) from None
        if done.returncode != 0 or not done.stdout.strip():
            raise ConvertError("%s could not be read." % name)
        return done.stdout.decode("utf-8", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ConvertError("%s is not a text, Word, RTF or OpenDocument file." % name) from None
