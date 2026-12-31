# SPDX-License-Identifier: MIT
"""Activities that read and write the worker's own Plane project.

A worker serves one product. TQ_PLANE_PROJE names it, and a call for another
product is refused. The Plane key is read from the file in TQ_PLANE_ANAHTAR.
"""

import asyncio
import os
import time
from socket import gaierror
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from temporalio import activity
from temporalio.exceptions import ApplicationError

import kuyruk
import plane


def _proje(proje_adi, *, sureli=False, tarama=False):
    beklenen = os.environ.get("TQ_PLANE_PROJE")
    if proje_adi not in plane.URUNLER or proje_adi != beklenen:
        raise ValueError("Bu işçi yalnız %s projesinden iş alır." % beklenen)
    if sureli:
        return plane.ortamdan(proje_adi, istek=_sureli_istek())
    if tarama and os.environ.get("TQ_KILIT"):
        key = plane.anahtar_oku(os.environ["TQ_PLANE_ANAHTAR"])
        call = plane.http_istek(os.environ["TQ_PLANE_URL"], key, zaman_asimi=30, tarama=True)
        return plane.ortamdan(proje_adi, istek=call)
    return plane.ortamdan(proje_adi)


def _sureli_istek():
    # Leave room within the five-minute activity for GitHub checks (45+45+30s).
    deadline = time.monotonic() + 150
    reserved = False
    key = plane.anahtar_oku(os.environ["TQ_PLANE_ANAHTAR"])

    def request(method, path, body=None):
        nonlocal reserved
        # After the last eligibility read, allow a separate window for the
        # reservation PATCH and the subsequent ownership check.
        if method == "PATCH":
            reserved = True
        left = deadline + (80 if reserved else 0) - time.monotonic()
        if left <= 0:
            raise TimeoutError("Plane istek süresi doldu.")
        # Temporal retries the same reservation. The persistent poller rechecks
        # unclaimed tasks after its idle wait, including after a 429 response.
        call = plane.http_istek(os.environ["TQ_PLANE_URL"], key,
                                zaman_asimi=min(30, left), deneme=1)
        try:
            result = call(method, path, body)
        except (URLError, TimeoutError, ConnectionError) as exc:
            # Only repeat an unreserved read. Do not restart the whole list
            # or retry a possibly successful write after a lost response.
            if method != "GET" or reserved or not _gecici(exc):
                raise
            delay = 2
            if isinstance(exc, HTTPError):
                raw = (exc.headers or {}).get("Retry-After")
                if raw is not None and (not raw.isdecimal() or len(raw) > 3):
                    raise
                delay = max(1, int(raw)) if raw else (10 if exc.code == 429 else 2)
            if delay + 1 >= deadline - time.monotonic():
                raise
            time.sleep(delay)
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("Plane okuma süresi doldu.") from exc
            retry = plane.http_istek(os.environ["TQ_PLANE_URL"], key,
                                     zaman_asimi=min(30, left), deneme=1)
            result = retry(method, path, body)
        if not reserved and time.monotonic() >= deadline:
            raise TimeoutError("Plane okuma süresi doldu.")
        return result

    return request


@activity.defn(name="plane_gorev_al")
def plane_gorev_al(proje_adi, hesap, yayin=None):
    kuyruk.hesaplari_dogrula([hesap], proje_adi)
    if proje_adi == "idpass" and (yayin is not None or os.environ.get("TQ_IDPASS_LISTE")):
        if yayin is None:
            raise ValueError("Yayın işçisi ayrı görev listesi bekliyor.")
        info = activity.info()
        port = urlsplit("//" + os.environ["TQ_TEMPORAL"]).port
        receipt = os.path.join(os.environ["TQ_CALISMA_KOK"],
                               f"claim-{port}-{info.workflow_run_id}-{info.activity_id}")
        try:
            return _idpass_al(hesap, yayin, receipt)
        except (URLError, TimeoutError, ConnectionError) as exc:
            # The continuous workflow polls again when idle. After a reservation,
            # only the same activity may retry, even if a later read failed.
            if "TQ_IDPASS_KAPASITE" not in os.environ or not _gecici(exc):
                raise
            try:
                os.stat(receipt, follow_symlinks=False)
            except FileNotFoundError:
                activity.logger.warning("Plane bağlantısı kesildi. idpass listeyi yeniden okuyacak.")
                return None
            raise
    try:
        proje = _proje(proje_adi, tarama=True)
        if proje_adi == "corecore" and os.environ.get("TQ_KILIT"):
            proje.pay_acik = _pay_acik
        return proje.gorev_al(hesap)
    except plane.TaramaBekliyor as exc:
        raise ApplicationError("Plane taraması ertelendi.", type="PlaneScanDeferred") from exc


def _pay_acik(pay):
    from temporalio.client import Client

    async def sorgu():
        host = urlsplit("//" + os.environ["TQ_TEMPORAL"]).hostname
        total = plane.plane_payi()[1]
        client = await Client.connect(f"{host}:{7232 + (pay or total)}", namespace="agentix")
        h = client.get_workflow_handle("agentix-plane-corecore")
        d = await h.query("durum")
        return not d["duraklatma_nedeni"] and not d.get("durdur_istendi")

    try:
        return asyncio.run(asyncio.wait_for(sorgu(), timeout=4))
    except Exception:
        return False


def _gecici(exc):
    if isinstance(exc, HTTPError):
        return exc.code in (408, 429, 500, 502, 503, 504)
    cause = exc.reason if isinstance(exc, URLError) else exc
    return isinstance(cause, (TimeoutError, ConnectionError, gaierror))


def _idpass_al(hesap, yayin, receipt):
    import idpass_yayin
    project = _proje("idpass", sureli="TQ_IDPASS_KAPASITE" in os.environ)
    rows, port = idpass_yayin.config(project, hesap)

    if "TQ_IDPASS_KAPASITE" in os.environ and not os.path.exists(receipt):
        todo = project.durumlar()["Todo"]
        ids = {i["id"] for i in project.isler() if i["state"] == todo}
        rows = [r for r in rows if r["key"] in yayin["active"] or
                (r["id"] in ids and r["port"] == port and r["mode"] == "code")]
        if not any(r["id"] in ids and r["key"] not in yayin["active"] for r in rows):
            return None
    return idpass_yayin.claim(project, rows, port, yayin["active"], yayin["done"],
                                receipt, idpass_yayin.open_files())


@activity.defn(name="plane_sonuc_yaz")
def plane_sonuc_yaz(proje_adi, plane_id, sonuc, hesap):
    project = _proje(proje_adi)
    if proje_adi == "idpass" and os.environ.get("TQ_IDPASS_LISTE"):
        import idpass_yayin
        rows, port = idpass_yayin.config(project, hesap)
        if not any(r["id"] == plane_id and r["port"] == port and r["mode"] == "code" for r in rows):
            raise ValueError("Başka kuyruğun görevine yazılamaz.")
        return idpass_yayin.result(project, plane_id, sonuc, hesap)
    project.sonuc_yaz(plane_id, sonuc, hesap)
