# SPDX-License-Identifier: MIT
"""TaskX reads one queue per project. Owner decision, 26 December 2026."""
import json
import re
import unittest
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[1] / "compose.yaml"


def taskx_kuyruklari():
    metin = COMPOSE.read_text(encoding="utf-8")
    blok = re.search(r"TQ_KUYRUKLAR: >-\n((?:        .*\n)+)", metin).group(1)
    deger = " ".join(satir.strip() for satir in blok.splitlines())
    deger = deger.replace("${TEMPORAL_IP}", "100.64.0.1").replace("${TEMPORAL2_PORT:-7234}", "7234")
    return json.loads(deger)


class TaskxKuyrukTest(unittest.TestCase):
    def test_temporal_1_idpass_temporal_2_corecore(self):
        self.assertEqual(taskx_kuyruklari(), [
            {"proje": "idpass", "adres": "temporal:7233", "akis": "agentix-plane-idpass"},
            {"proje": "corecore", "adres": "100.64.0.1:7234", "akis": "agentix-plane-corecore"},
        ])


if __name__ == "__main__":
    unittest.main()
