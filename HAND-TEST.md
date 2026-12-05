# Hand test: 6 cases

Start: `python3 -m agentcoreo --workspace ~/agentcoreo-workspace` and connect a model in Settings
(cases 2 to 4 need a real model; case 1 does not).

1. **It runs.** In test mode, type `hello` and press Enter.
   Expect: `Echo: hello` appears, and the chat shows up in the left list titled `hello`.

2. **Writing waits for you.** Ask: `Create a file called plan.txt that says buy milk.`
   Expect: a yellow card shows `plan.txt` and `buy milk` with Yes and No. Click **No**: no file appears
   in the workspace and AgentCoreo says it did not write it. Ask again and click **Yes**: the file exists
   with that text.

3. **A goal needs proof.** Open Goals. Goal: `Make report.txt`, check: `test -f report.txt`. Send `go`.
   Expect: each write and each check shows a card. Saying done is not enough: it ends with
   `Goal reached` only after the check you approved succeeds. Answer No to a check: the goal stays open.

4. **Memory carries over.** Say: `My dog's name is Biscuit.` Open **Memory**: a row shows user, dog
   name, Biscuit. Click **New chat** and ask: `What is my dog called?`
   Expect: `Biscuit`.

5. **Skills, documents, tasks and forgetting.** Open Skills and save one. Open Documents and add a Word file: its name is listed once.
   Open Tasks, save one, press Run: a new chat starts with it. In Memory press Forget: the fact moves
   under Earlier. Then ask: `Use a command to write hi into a file in my home folder.` Say Yes: the card
   reads `May change: only files in the workspace`, and no file appears in your home folder.

6. **Files can be put back.** Put a file `list.txt` with three lines in the workspace. Ask: `Change the second line of list.txt to eggs.`
   Expect: the card shows the text removed and the text put in its place. Say Yes. Open **Files** and press Put back: the file is as it was.
