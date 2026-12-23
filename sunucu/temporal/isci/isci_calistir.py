"""Start the queue worker. It runs until it is stopped with Ctrl+C or kill.

Required: TQ_TEMPORAL, the Temporal address such as "<tailscale-ip>:7233".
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

NAMESPACE = os.environ.get("TQ_NAMESPACE", "agentix")
GOREV_KUYRUGU = "agentix-urun-isleri-v1"


async def main():
    adres = os.environ.get("TQ_TEMPORAL")
    if not adres:
        sys.exit("TQ_TEMPORAL değişkeni gerekli. Örnek: 100.64.0.1:7233")
    client = await Client.connect(adres, namespace=NAMESPACE)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as havuz:
        worker = Worker(
            client,
            task_queue=GOREV_KUYRUGU,
            workflows=[akis.KuyrukAkisi],
            activities=[etkinlik.ajan_calistir],
            activity_executor=havuz,
            max_concurrent_activities=4,
        )
        print("İşçi çalışıyor: %s %s %s" % (adres, NAMESPACE, GOREV_KUYRUGU), flush=True)
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
