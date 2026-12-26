# SPDX-License-Identifier: MIT
"""TaskX reads one queue per project. Owner decision, 26 December 2026."""
import json
import re
import unittest
from pathlib import Path

COMPOSE = Path(__file__).resolve().parents[1] / "compose.yaml"


def ayar(ad):
    metin = COMPOSE.read_text(encoding="utf-8")
    blok = re.search(ad + r": >-\n((?:        .*\n)+)", metin).group(1)
    deger = " ".join(satir.strip() for satir in blok.splitlines())
    deger = deger.replace("${TEMPORAL_IP}", "100.64.0.1").replace("${TEMPORAL2_PORT:-7234}", "7234")
    return json.loads(deger)


def taskx_kuyruklari():
    return ayar("TQ_KUYRUKLAR")


class TaskxKuyrukTest(unittest.TestCase):
    def test_temporal_1_idpass_and_both_servers_corecore(self):
        # Owner decision, 26 December 2026: both servers develop corecore, each takes half of the items.
        self.assertEqual(taskx_kuyruklari(), [
            {"proje": "idpass", "adres": "temporal:7233", "akis": "agentix-plane-idpass"},
            {"proje": "corecore", "adres": "temporal:7233", "akis": "agentix-plane-corecore"},
            {"proje": "corecore", "adres": "100.64.0.1:7234", "akis": "agentix-plane-corecore"},
            {"proje": "corecore-web", "adres": "temporal:7233", "akis": "agentix-plane-corecore-web"},
        ])

    def test_plane_sinyali_iki_kuyruga_gider(self):
        # A Plane change sends "yenile" to every queue of its own project.
        self.assertEqual(ayar("TQ_SINYAL_HEDEFLER"), [
            {"proje_kimligi": "${IDPASS_PROJE_KIMLIGI:?IDPASS_PROJE_KIMLIGI gerekli}",
             "adres": "temporal:7233", "akis": "agentix-plane-idpass"},
            {"proje_kimligi": "${CORECORE_PROJE_KIMLIGI:?CORECORE_PROJE_KIMLIGI gerekli}",
             "adres": "temporal:7233", "akis": "agentix-plane-corecore"},
            {"proje_kimligi": "${CORECORE_PROJE_KIMLIGI:?CORECORE_PROJE_KIMLIGI gerekli}",
             "adres": "100.64.0.1:7234", "akis": "agentix-plane-corecore"},
            {"proje_kimligi": "${CORECORE_WEB_PROJE_KIMLIGI:?CORECORE_WEB_PROJE_KIMLIGI gerekli}",
             "adres": "temporal:7233", "akis": "agentix-plane-corecore-web"},
        ])


if __name__ == "__main__":
    unittest.main()
