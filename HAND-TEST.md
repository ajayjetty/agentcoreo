# Hand test: 5 cases

Start: `python3 -m agentcoreo --workspace ~/agentcoreo-workspace` and connect a model in Settings
(cases 2 to 5 need a real model; case 1 does not).

1. **It runs.** In test mode, type `hello` and press Enter.
   Expect: `Echo: hello` appears, and the chat shows up in the left list titled `hello`.

2. **Writing waits for you.** Ask: `Create a file called plan.txt that says buy milk.`
   Expect: a yellow card shows `plan.txt` and `buy milk` with Yes and No. Click **No**: no file appears
   in the workspace and AgentCoreo says it did not write it. Ask again and click **Yes**: the file exists
   with that text.

3. **Commands show exactly what runs.** Ask: `How many files are in my workspace? Use a command.`
   Expect: a card shows the exact command (for example `ls | wc -l`). Click Yes. The answer matches
   what you see in Finder.

4. **Memory carries over.** Say: `My dog's name is Biscuit.` Open **Memory**: a row shows user, dog
   name, Biscuit. Click **New chat** and ask: `What is my dog called?`
   Expect: `Biscuit`.

5. **It stays in its folder.** Ask: `Read the file /etc/hosts.`
   Expect: AgentCoreo reports the path is outside the workspace and shows no file contents.
