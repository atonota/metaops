"""Start the queue worker. It runs until it is stopped with kill.

Required: TQ_TEMPORAL, the Temporal address such as "<tailscale-ip>:7233".
With TQ_PLANE_PROJE (idpass or corecore) the worker serves that Plane project
on its own task queue. It also needs TQ_PLANE_URL and TQ_PLANE_ANAHTAR, the
path of the file that holds the Plane key.
"""

import asyncio
import concurrent.futures
import os
import sys

from temporalio.client import Client
from temporalio.worker import Worker

# -I removes the script folder from the import path; add it back.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import akis
import etkinlik
import plane_akis
import plane_etkinlik
import degisiklik_testi

NAMESPACE = os.environ.get("TQ_NAMESPACE", "agentix")
GOREV_KUYRUGU = "agentix-urun-isleri-v2"
# Nine accounts run at once, plus short Plane calls. Eight slots were too few.
ESZAMANLI = int(os.environ.get("TQ_ESZAMANLI", "16"))


def plane_kuyrugu(proje):
    """Task queue and workflow id of one Plane project."""
    return "agentix-plane-" + proje


async def main():
    adres = os.environ.get("TQ_TEMPORAL")
    if not adres:
        sys.exit("TQ_TEMPORAL değişkeni gerekli. Örnek: 100.64.0.1:7233")
    client = await Client.connect(adres, namespace=NAMESPACE)
    proje = os.environ.get("TQ_PLANE_PROJE")
    if proje:
        if proje not in ("idpass", "corecore", "corecore-web") or not os.environ.get("TQ_PLANE_URL") or not os.environ.get("TQ_PLANE_ANAHTAR"):
            sys.exit("TQ_PLANE_PROJE idpass, corecore ya da corecore-web olur. TQ_PLANE_URL ve TQ_PLANE_ANAHTAR gerekli.")
        kuyruk, akislar = plane_kuyrugu(proje), [plane_akis.PlaneAkisi]
        etkinlikler = [etkinlik.ajan_calistir, plane_etkinlik.plane_gorev_al, plane_etkinlik.plane_sonuc_yaz]
    else:
        kuyruk, akislar, etkinlikler = GOREV_KUYRUGU, [akis.KuyrukAkisi], [etkinlik.ajan_calistir]
    size = ESZAMANLI
    if proje == "idpass" and os.environ.get("TQ_IDPASS_LISTE") and "TQ_IDPASS_KAPASITE" in os.environ:
        if not os.path.isfile(os.environ["TQ_PLANE_ANAHTAR"]):
            sys.exit("Plane anahtar dosyası bulunamadı.")
        size = max(size, plane_akis.release_capacity(os.environ["TQ_IDPASS_KAPASITE"]) + 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=size) as havuz:
        worker = Worker(
            client,
            task_queue=kuyruk,
            workflows=akislar,
            activities=etkinlikler,
            activity_executor=havuz,
            max_concurrent_activities=size,
        )
        print("İşçi çalışıyor: %s %s %s" % (adres, NAMESPACE, kuyruk), flush=True)
        if proje == "corecore" and os.environ.get("TQ_TEST_HAVUZU") == "1":
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as test_pool:
                tests = Worker(
                    client, task_queue=kuyruk + "-test",
                    activities=[degisiklik_testi.degisiklik_sina],
                    activity_executor=test_pool, max_concurrent_activities=5,
                )
                async with tests:
                    await worker.run()
                return
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
