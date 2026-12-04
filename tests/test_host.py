from pathlib import Path
import tempfile
from threading import Event
import unittest

from rengine.experiments import run_agent_python
from rengine.health import doctor


class HostTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.health = doctor(self.root)
        if not self.health["network_isolated_sandbox"]["ok"]:
            self.skipTest(self.health["network_isolated_sandbox"]["detail"])

    def test_sandboxed_compute_observes_no_host_data_or_network_interfaces(self):
        if not self.health["user_scope"]["ok"]:
            self.skipTest(self.health["user_scope"]["detail"])
        sentinel = self.root / "host-secret-fixture"
        sentinel.write_text("test data")
        source = f"""
import os
import socket
from pathlib import Path
assert not Path({str(sentinel)!r}).exists()
assert 'DBUS_SESSION_BUS_ADDRESS' not in os.environ
assert set(name for _, name in socket.if_nameindex()) <= {{'lo'}}
assert sum(range(10)) == 45
print('exact computation completed')
"""
        result = run_agent_python(source, seed=5, scope="range(10)", method="exact", stop=Event())
        self.assertEqual(result["outcome"], "ok", result)
        self.assertIn("exact computation completed", result["stdout"])
