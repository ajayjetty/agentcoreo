# Upgrading

1. Stop AgentCoreo (Ctrl+C in its terminal).
2. Copy your data folder, `~/.agentcoreo`, somewhere safe.
3. Get the new code with `git pull` and start AgentCoreo as before. Your chats, facts and settings open in the new version.

**Going back:** check out the older tag, and put your copy of the data folder back. Version 7.0.0 and older cannot save into
data a newer version has opened. The version before this one is `v12.0.0`.

`python3 scripts/upgrade_check.py v1.0.0 v7.0.0` makes data with each older version, opens it with this code and compares every row.
