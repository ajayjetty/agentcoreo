# Known issues

How often each happens is unknown unless stated.

- **No type checker runs on the code.** Installing one is a download.
- **Version 7.0.0 and older cannot save into data a newer version has opened.** Keep a copy before upgrading, see UPGRADING.md.
- **A model call that fails before the service reports its tokens is not in the list of calls.**
- **An approved command can read every file you can,** unless you switched on "may not read the rest of my home folder"; even then it can read
  system files, other disks, and files directly in the system temporary folder. It can use the network unless you switched that off.
  Outside macOS none of the switches apply and it can also change any file you can.
- **An approved click does whatever the page's own code does.**
- **A declined message stays in the chat,** so later messages may be declined too. Use Edit and resend on it.
- **Reloading the page stops the running answer.**
- **Document search matches words, not meaning.**
- **Not checked yet:** a real OpenAI-compatible or Ollama service, a real Slack or Telegram message, `pip install`, browser control on a public site.

## Release checks that do not pass yet

Details and evidence are in `quality/EVIDENCE.md`.

- No type checker (B1). No gitleaks run on the history (H1) and no axe run on the screens (M1); other checks stand in for both.
- Documents, the browser and messages have not met a real model yet (C6, D7).
- One real-model task fails: the service declines the typed-link task because its stand-in page looks like data theft.
- No license, no named maintainer, no address for security reports (L6).
- No name check with the owner's word list (C5, H4), and no owner read of this file before a release (N3).
- The GitHub link in the README opens only for people with access while the repo is private (L5).
- No user has reported a fault yet, so the only ones tested for are those our own runs found (D3).
