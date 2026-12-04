# Known issues

How often each happens is unknown unless stated.

- **No type checker runs on the code.** Installing one is a download.
- **Version 7.0.0 and older cannot save into data a newer version has opened.** Keep a copy before upgrading, see UPGRADING.md.
- **A model call that fails before the service reports its tokens is not in the list of calls.**
- **An approved command can read every file you can,** and can use the network unless you switched that off. Outside macOS it can also change any file you can.
- **An approved click does whatever the page's own code does.**
- **A declined message stays in the chat,** so later messages may be declined too. Use Edit and resend on it.
- **Reloading the page stops the running answer.**
- **Document search matches words, not meaning.**
- **Not checked yet:** a real OpenAI-compatible or Ollama service, a real Slack or Telegram message, `pip install`, browser control on a public site.
