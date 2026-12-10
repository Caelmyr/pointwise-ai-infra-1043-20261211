import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gramlift.desk.service import Desk


FIXTURE = Path(__file__).resolve().parents[1] / "data/recovery.json"


def case():
    return json.loads(FIXTURE.read_text())


class DeskCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.desk = Desk(self.root)
        self.boot = self.desk.load(FIXTURE)

    def core_plan(self, tag="sample-13"):
        return self.desk.plan("replay-13", ["core"], 1, tag)
