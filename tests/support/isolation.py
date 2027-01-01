"""
Keep tests away from the real data folder.

IsolatedState points OCTOPUSSY_DATA_DIR at a temporary folder, redirects the persisted
state of the web console singletons (scheduler tasks, tool permissions, users, cookie
secret) there and sets the login requirement of the console. stop() restores everything.
"""
import os
import shutil
import tempfile


class IsolatedState:
    def __init__(self, require_login: bool = False):
        self.require_login = require_login
        self.root = None
        self._saved = {}

    def start(self) -> str:
        from octopussy.ui import server
        self.root = tempfile.mkdtemp(prefix="octo_state_")
        self._saved = {
            "env": os.environ.get("OCTOPUSSY_DATA_DIR"),
            "login": server.REQUIRE_LOGIN,
            "sched_path": server.scheduler.persistence_path,
            "disabled": set(server.DISABLED_TOOLS),
        }
        os.environ["OCTOPUSSY_DATA_DIR"] = self.root
        server.REQUIRE_LOGIN = self.require_login
        server.scheduler.persistence_path = os.path.join(self.root, "scheduler", "tasks.json")
        server.reset_auth()
        return self.root

    def stop(self) -> None:
        from octopussy.ui import server
        if self._saved.get("env") is None:
            os.environ.pop("OCTOPUSSY_DATA_DIR", None)
        else:
            os.environ["OCTOPUSSY_DATA_DIR"] = self._saved["env"]
        server.REQUIRE_LOGIN = self._saved.get("login")
        server.scheduler.persistence_path = self._saved.get("sched_path")
        server.DISABLED_TOOLS.clear()
        server.DISABLED_TOOLS.update(self._saved.get("disabled", set()))
        server.reset_auth()
        if self.root:
            shutil.rmtree(self.root, ignore_errors=True)
