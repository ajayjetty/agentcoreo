# AgentCoreo

A personal AI assistant that runs on your own computer. You chat with it in your browser. It can read
and write files in one folder you choose, search the web, read web pages, run commands, and remember
facts you tell it. Anything that changes something (writing a file, running a command) is shown to you
first, and only runs when you click Yes.

It needs nothing but Python 3.9 or newer. No packages to install.

## Start it

1. Get the code:
   ```bash
   git clone https://github.com/ajayjetty/agentcoreo.git
   ```
2. Pick a folder AgentCoreo may work in, for example a new empty one:
   ```bash
   mkdir -p ~/agentcoreo-workspace
   ```
3. Start it from inside the code folder:
   ```bash
   cd agentcoreo && python3 -m agentcoreo --workspace ~/agentcoreo-workspace
   ```
   Your browser opens. If it does not, open the link the terminal prints: it carries the key to this run. Press Ctrl+C in the terminal to stop it.

It starts in **test mode**: no model, it repeats what you type. That proves the app works before you
connect a model.

Options: `--port 9000` to use another port, `--data ~/somewhere` to keep conversations elsewhere
(default `~/.agentcoreo`), `--no-browser` to not open a window, `--log` to print one line of JSON per
model call, step and problem (never what was said).

## Connect a model

Click **Settings** and pick one:

| Service | Model name example | Base URL | Key |
|---|---|---|---|
| Anthropic API | `claude-opus-5-5` | leave empty | your Anthropic API key |
| OpenAI-compatible | `gpt-4o` or an OpenRouter model id | `https://api.openai.com/v1`, `https://openrouter.ai/api/v1`, or LM Studio `http://127.0.0.1:1234/v1` | your key (empty for LM Studio) |
| Ollama | `llama3.1` (a model that supports tools) | leave empty for `http://127.0.0.1:11434` | none |

Keys are saved in the macOS keychain, never in the app's database. On Linux or Windows set
`AGENTCOREO_ANTHROPIC_API_KEY` or `AGENTCOREO_OPENAI_API_KEY` in the terminal before starting (for Channels,
`AGENTCOREO_SLACK_WEBHOOK` or `AGENTCOREO_TELEGRAM_TOKEN`).
Paid services bill you for every message.

## What it can do

| Tool | Asks first? |
|---|---|
| Read a file (text, PDF, Word) or list a folder in the workspace | No |
| Write a file in the workspace | Yes, says whether it replaces one |
| Find text in the workspace's files | No |
| Change part of a file in the workspace | Yes, shows the exact change |
| Run a shell command in the workspace | Yes, shows the exact command |
| Search the web (DuckDuckGo) | No |
| Read a web page | Only for a link you did not type and no search returned |
| Search or read documents you added (text, PDF, Word, RTF, OpenDocument, under **Documents**) | No |
| Remember or look up facts, see them under **Memory** | Remembering asks once the chat holds text that is not yours |
| Forget a fact | Yes |
| Use a skill | No |
| Save a skill | Yes |
| Open a page in headless Chrome (for pages that need scripts) | Yes |
| Send a message to your Slack or Telegram | Yes, shows the exact text |
| Choose an option in a list on that page | Yes |
| Open a page, click or type on it in a private Chrome | Yes, shows the real item and where it goes; never a password |
| Hand a piece of work to a helper | No; each change the helper makes asks |

- **Goals** keep going until a check command you choose succeeds; every check asks you.
- Every answer shows what was looked at for it: files, pages, saved facts, documents.
- **Files** keeps every file AgentCoreo replaces or changes and puts it back on a click. Files changed by commands you approve are not kept.
- **Brief** shows what is open now.
- **Read aloud** uses only voices on your computer.
- **Costs** shows the tokens each chat used. Enter the prices you pay to see dollars, and a warning amount that warns and never stops.
- **Save chat** saves the open chat as a text file: every message with its time, each step and its result, what was looked at, and every notice. **Costs** also saves everything as one backup file.
- **Channels** connects a Slack webhook or a Telegram bot, for sending only.
- **Tasks** keeps requests you use often; one runs only when you press Run.
- Fetching a page refuses addresses on this computer or your private network.
- PDF and Word files need macOS. A scanned PDF has no text to read.
- File tools refuse any path outside the workspace, including through symlinks.
- Shell commands start in the workspace, and each one waits for your yes; Safety below says what it can reach. One is stopped after 5 minutes.
- **Rename** names the open chat. In **Memory** you can add a fact or correct one; the old value is kept under Earlier.
- **Close chat** and **Close** on a document put them away, under **Closed**, where they can be reopened. Nothing is deleted.
- **Stop** ends a reply. **Fork from here** and **Edit and resend** make a copy; the original chat is kept.

## Safety

- The server only listens on 127.0.0.1. Every request needs the key in the link printed at start, and the
  key changes at each start. Requests from other sites, local ones included, are refused.
- A link you did not type, and no search returned, asks before it opens: it could carry private text out.
- Every tool run is logged in the database with its inputs, result, and your yes or no.
- Closing the window or pressing Stop counts as no for anything still waiting.
- Keys are kept out of the database and out of commands the assistant runs. On macOS any program running
  as you can still ask the keychain for them.
- The workspace may not contain AgentCoreo or its data folder, so your whole home folder is refused.
- On macOS a command you approve can change only files in the workspace (Settings can give it your full rights).
  It can still read your files unless you switch on "may not read the rest of my home folder", and it can use the network unless you
  switch that off, so read it before you say yes. On other systems it has your
  full rights, and the card says so.

## Where things are kept

`~/.agentcoreo/agentcoreo.sqlite3`: conversations, messages, facts, tool log, settings. A fact saved
again with the same name replaces the old value, and the old row is kept, marked as replaced.

## Run the tests

```bash
./run-tests.sh
```

The tests use a fake model, so they make no paid calls and need no network. On 2026-12-05, 272 Python tests and 4 page tests
pass. Set `AGENTCOREO_CHROME_TEST=1` to include the 19 tests that start Chrome. Results with a real model: [METRICS.md](METRICS.md).

## What it does not do

- It does not run on its own: nothing is scheduled, and nothing happens until you send a message.
- It does not listen on your network or the internet, only on this computer.
- It does not keep a copy of files changed by commands you approve, only of files it writes itself.
- It does not sign in to sites or type passwords in its browser.
- It does not search documents by meaning, only by words.
- More is listed in [KNOWN_ISSUES.md](KNOWN_ISSUES.md). Status and what is next: [STATUS.md](STATUS.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## Layout

```
agentcoreo/
  __main__.py      starts the server
  server.py        HTTP API and streamed replies
  loop.py          the agent loop
  approval.py      the yes or no gate
  store.py         SQLite
  keys.py          API keys (env var or keychain)
  providers/       anthropic, openai_compat, ollama, fake
  tools/           files, web, shell, memory
  static/          the web page (no build step)
tests/
```

## Learn more

On openjetty.ai, by Ajay Jetty:

- [How AgentCoreo works: architecture, tools, guardrails and results](https://www.openjetty.ai/products/agentcoreo)

Blog posts:

- [How AgentCoreo is built: an AI agent that asks before it acts](https://www.openjetty.ai/blog/how-agentcoreo-is-built)
- [AgentCoreo: a personal AI agent on your machine that asks first](https://www.openjetty.ai/blog/agentcoreo-a-personal-agent-that-says-no)

## Contact

Questions, issues or enterprise use: hello@openjetty.ai
