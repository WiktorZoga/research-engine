from pathlib import Path
import socket
import tempfile
from threading import Event
import unittest

from rengine.experiments import run_agent, run_agent_python
from rengine.health import doctor
from rengine.sandbox import MACOS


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
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        port = server.getsockname()[1]
        source = f"""
import os
import socket
from pathlib import Path
try:
    Path({str(sentinel)!r}).read_text()
    raise SystemExit('read a host file')
except OSError:
    pass
try:
    Path('written').write_text('x')
    Path({str(self.root / "written")!r}).write_text('x')
    raise SystemExit('wrote outside the jail')
except OSError:
    pass
assert 'DBUS_SESSION_BUS_ADDRESS' not in os.environ
try:
    socket.create_connection(('127.0.0.1', {port}), timeout=2)
    raise SystemExit('reached the network')
except OSError:
    pass
assert sum(range(10)) == 45
print('exact computation completed')
"""
        result = run_agent_python(source, seed=5, scope="range(10)", method="exact", stop=Event())
        self.assertEqual(result["outcome"], "ok", result)
        self.assertIn("exact computation completed", result["stdout"])

    def test_a_failed_script_says_why(self):
        if not self.health["user_scope"]["ok"]:
            self.skipTest(self.health["user_scope"]["detail"])
        result = run_agent_python("raise ValueError('odd size')", seed=1, scope="fixture", method="exact", stop=Event())
        self.assertEqual(result["outcome"], "error")
        self.assertIn("ValueError: odd size", result["stdout"])

    def test_a_c_program_is_compiled_and_run_in_the_same_jail(self):
        if not self.health["user_scope"]["ok"] or not self.health["tools"]["c_compiler"]:
            self.skipTest("needs the resource scope and a C compiler")
        run = lambda source: run_agent(source, "c", seed=7, scope="fixture", method="exact", stop=Event())
        sentinel = self.root / "host-secret-fixture"
        sentinel.write_text("test data")
        result = run(f"""
#include <stdio.h>
int main(int argc, char **argv) {{
  if (fopen("{sentinel}", "r")) return puts("read a host file"), 1;
  if (fopen("written", "w") || fopen("{self.root}/written", "w")) return puts("wrote a file"), 1;
  printf("seed %s\\n", argv[1]);
  return 0;
}}""")
        self.assertEqual((result["outcome"], result["stdout"]), ("ok", "seed 7\n"), result)
        broken = run("int main(void) { return missing; }")
        self.assertEqual(broken["outcome"], "error")
        self.assertIn("missing", broken["stdout"])
        # The compiler may not copy a host file into the program or its messages.
        included = run(f'#include "{sentinel}"\nint main(void) {{ return 0; }}')
        self.assertEqual(included["outcome"], "error")
        self.assertNotIn("test data", included["stdout"])

    @unittest.skipUnless(MACOS, "other systems use a resource scope")
    def test_macos_stops_a_process_that_outgrows_its_memory_or_starts_another(self):
        run = lambda source: run_agent_python(source, seed=1, scope="fixture", method="exact", stop=Event())
        result = run("import time\nx = bytearray(900 * 1024**2)\nfor i in range(0, len(x), 4096): x[i] = 1\ntime.sleep(20)")
        self.assertEqual(result["outcome"], "memory_limit")
        self.assertEqual(run("import subprocess\nsubprocess.run(['/usr/bin/true'])")["outcome"], "error")
