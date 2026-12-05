# Changes

Each version is a git tag.

**13.0.0** (to go back: 12.0.0)
- A saved chat is the whole record: times, steps and results, what was looked at, and every notice.

**12.0.0** (to go back: 11.0.0)
- Rename a chat from the window.
- Add a fact or correct one in Memory; the old value is kept.

**11.0.0** (to go back: 10.0.0)
- Chats and documents can be closed and reopened under Closed. Nothing is deleted.

**10.0.0** (to go back: 9.0.0)
- A Settings switch keeps approved commands out of the rest of your home folder; every command card says what it may read.
- When nothing at all comes back from the model service, AgentCoreo tries once more and says so in the chat.
- Anthropic's prompt caching is used, so what every step sends again costs less. Costs has the two cache prices.

**9.0.0** (to go back: 8.0.0)
- PDF files can be added as documents and read in the workspace, with the reader built into macOS.
- Document search finds the closest passages when none has every word.
- Stop works at once, also while the model service says nothing.

**8.0.0** (to go back: 7.1.0)
- Find text in the workspace's files.
- Change part of a file, with the exact change on the card.
- Files AgentCoreo replaces are kept; a click under Files puts one back.
- Every answer shows what was looked at for it.
- The card for writing a file says whether it replaces one. If the file changes before your yes, nothing is written.
- Looking up a fact under the wrong name shows which facts are on file.
- `--log` prints one line of JSON per model call, step and problem.

**7.1.0** (to go back: 7.0.0, with the copy of your data made before upgrading)
- A chat keeps working after the app closed during a step, after "Fork from here" on an answer with steps, and after an empty answer.
- Wrong values, from the window or from a model, are refused clearly and nothing is saved.
- A model service that hangs, hangs up or refuses is explained in plain words, kept with the chat.
- Saved figures keep their basis. Settings and chat titles keep their old values. Model calls keep the time they took.
- A page read before it finished loading says so.
- Panels have names for screen readers, small buttons are readable, and Settings fits a phone.

**7.0.0** A switch takes the network away from approved commands on macOS.

**6.0.0** On macOS approved commands change only files in the workspace.

**5.0.0** Token use and cost, with a warning that never stops. Cut-off answers are reported. Chat export and backup.

**4.2.0** Browser control. **4.1.0** First security review. **4.0.0** Goals, helpers, brief, read aloud, phone layout.

**3.0.0** Skills, page rendering, Slack and Telegram messages.

**2.0.0** Documents, memory history, saved tasks.

**1.0.0** Chat, files, web, commands, memory, one approval gate.
