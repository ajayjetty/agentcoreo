# Known issues

How often each happens is unknown unless stated.

- **No type checker runs on the code.** Installing one is a download.
- **Facts have no column for the basis of a figure** (for example "per month").
- **How long a model call took is not recorded.** Tokens and cost are.
- **A page that is still loading after 90 seconds is read as it is,** with no note that it was not finished.
- **An approved command can read every file you can,** and can use the network unless you switched that off. Outside macOS it can also change any file you can.
- **An approved click does whatever the page's own code does.**
- **A declined message stays in the chat,** so later messages may be declined too. Use Edit and resend on it.
- **Reloading the page stops the running answer.**
- **Document search matches words, not meaning.**
- **Not checked yet:** a real OpenAI-compatible or Ollama service, a real Slack or Telegram message, `pip install`, browser control on a public site.
