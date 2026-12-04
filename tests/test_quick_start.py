"""[L3] The README's own start commands, run as written in an empty home folder, end in a working chat."""
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class QuickStartTest(unittest.TestCase):
    def test_readme_start(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            part = f.read().split("## Start it")[1].split("\n## ")[0]
        clone, folder, start = [c.strip() for c in re.findall(r"```bash\n(.*?)```", part, re.S)]
        self.assertTrue(clone.endswith("/agentcoreo.git"))  # the copy below stands in for the download
        with tempfile.TemporaryDirectory() as home:
            shutil.copytree(os.path.join(ROOT, "agentcoreo"), os.path.join(home, "agentcoreo", "agentcoreo"))
            env = {"HOME": home, "PATH": os.environ["PATH"]}
            subprocess.run(folder, shell=True, cwd=home, env=env, check=True)
            app = subprocess.Popen(start + " --no-browser --port 0", shell=True, cwd=home, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, start_new_session=True)
            try:
                line = app.stdout.readline()
                port, key = re.search(r"127\.0\.0\.1:(\d+)/#key=(\S+)", line).groups()

                def post(path, body):
                    c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=10)
                    c.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "X-AgentCoreo-Key": key})
                    return c.getresponse().read().decode()
                chat = json.loads(post("/api/conversations", {}))["id"]
                self.assertIn("Echo: hello", post("/api/conversations/%s/messages" % chat, {"text": "hello"}).replace('"}\n\nevent: text\ndata: {"text": "', ""))
            finally:
                os.killpg(app.pid, signal.SIGTERM)  # only the app started here
                app.wait()
                app.stdout.close()
