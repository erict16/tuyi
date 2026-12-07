"""The desktop window must open Tuyi's own page, even when another program holds port 8765."""

import socket
import unittest

from desktop.launcher import _pick_port, _port_free


class LauncherPortTests(unittest.TestCase):
    def test_taken_port_gets_another(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            taken = busy.getsockname()[1]
            self.assertFalse(_port_free(taken))
            port = _pick_port(taken)
            self.assertNotEqual(port, taken)
            self.assertTrue(_port_free(port))

    def test_free_port_is_kept(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.assertEqual(_pick_port(port), port)


if __name__ == "__main__":
    unittest.main()
