"""Turn a file into text. PDF and Office formats use readers that ship with macOS, shut off from the network and from writing."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import List

from .keys import without_keys

OFFICE = {".docx": "docx", ".doc": "doc", ".rtf": "rtf", ".odt": "odt"}
NOT_TEXT = (".pdf", ".docx", ".doc", ".odt")  # files whose own bytes are no use to read
NO_REACH = "(version 1)(allow default)(deny network*)(deny file-write*)"
READ_PDF = """ObjC.import('PDFKit');
function run() {
  const doc = $.PDFDocument.alloc.initWithData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile);
  return JSON.stringify(doc.isNil() ? {} : {locked: doc.isLocked, text: ObjC.unwrap(doc.string) || ''});
}"""


class ConvertError(Exception):
    pass


def _read_with(command: List[str], name: str, data: bytes) -> str:
    if not all(shutil.which(c) for c in ("sandbox-exec", command[0])):
        raise ConvertError("Reading %s needs macOS." % name)
    try:
        done = subprocess.run(["sandbox-exec", "-p", NO_REACH] + command, input=data, capture_output=True, timeout=120, env=without_keys())
    except subprocess.TimeoutExpired:
        raise ConvertError("%s took too long to read." % name) from None
    if done.returncode != 0 or not done.stdout.strip():
        raise ConvertError("%s could not be read." % name)
    return done.stdout.decode("utf-8", "replace")


def _pdf(name: str, data: bytes) -> str:
    found = json.loads(_read_with(["osascript", "-l", "JavaScript", "-e", READ_PDF], name, data))
    if found.get("locked"):
        raise ConvertError("%s is locked with a password." % name)
    if "text" not in found:
        raise ConvertError("%s could not be read." % name)
    if not found["text"].strip():
        raise ConvertError("%s has no text in it. It may be a scan." % name)
    return found["text"]


def to_text(name: str, data: bytes) -> str:
    extension = os.path.splitext(name)[1].lower()
    if extension == ".pdf":
        return _pdf(name, data)
    if extension in OFFICE:
        return _read_with(["textutil", "-convert", "txt", "-format", OFFICE[extension], "-encoding", "UTF-8", "-stdin", "-stdout"], name, data)
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ConvertError("%s is not a text, PDF, Word, RTF or OpenDocument file." % name) from None
