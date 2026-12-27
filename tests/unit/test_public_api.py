import unittest

import nce


class PublicApiTests(unittest.TestCase):
    def test_version_and_exports(self):
        self.assertTrue(nce.__version__.startswith("1.4.3"))
        self.assertTrue(callable(nce.NCEWriter))
        self.assertTrue(callable(nce.NCEReader))
        self.assertTrue(callable(nce.NCEArchiveEditor))


if __name__ == "__main__":
    unittest.main()
