import unittest
from unittest.mock import patch

import run


class RunnerTests(unittest.TestCase):
    def test_selects_multiple_modules(self):
        with patch.object(run, "listar_modulos", return_value=["one", "two"]):
            self.assertEqual(run.selecionar_modulos(["one", "two"]), ["one", "two"])

    def test_rejects_unknown_module(self):
        with patch.object(run, "listar_modulos", return_value=["one"]):
            self.assertEqual(run.selecionar_modulos(["missing"]), [])


if __name__ == "__main__":
    unittest.main()
