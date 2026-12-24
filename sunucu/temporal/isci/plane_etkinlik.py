# SPDX-License-Identifier: MIT
"""Activities that read and write the worker's own Plane project.

A worker serves one product. TQ_PLANE_PROJE names it, and a call for another
product is refused. The Plane key is read from the file in TQ_PLANE_ANAHTAR.
"""

import os

from temporalio import activity

import kuyruk
import plane


def _proje(proje_adi):
    beklenen = os.environ.get("TQ_PLANE_PROJE")
    if proje_adi not in plane.URUNLER or proje_adi != beklenen:
        raise ValueError("Bu işçi yalnız %s projesinden iş alır." % beklenen)
    return plane.ortamdan(proje_adi)


@activity.defn(name="plane_gorev_al")
def plane_gorev_al(proje_adi, hesap, yayin=None):
    kuyruk.hesaplari_dogrula([hesap], proje_adi)
    if proje_adi == "idpass" and (yayin is not None or os.environ.get("TQ_IDPASS_LISTE")):
        import idpass_yayin
        if yayin is None:
            raise ValueError("Yayın işçisi ayrı görev listesi bekliyor.")
        project = _proje(proje_adi)
        rows, port = idpass_yayin.config(project, hesap)
        info = activity.info()
        receipt = os.path.join(os.environ["TQ_CALISMA_KOK"],
                               f"claim-{port}-{info.workflow_run_id}-{info.activity_id}")
        if "TQ_IDPASS_KAPASITE" in os.environ and not os.path.exists(receipt):
            todo = project.durumlar()["Todo"]
            ids = {i["id"] for i in project.isler() if i["state"] == todo}
            rows = [r for r in rows if r["key"] in yayin["active"] or
                    (r["id"] in ids and r["port"] == port and r["mode"] == "code")]
            if not any(r["id"] in ids and r["key"] not in yayin["active"] for r in rows):
                return None
        return idpass_yayin.claim(project, rows, port, yayin["active"], yayin["done"],
                                    receipt, idpass_yayin.open_files())
    return _proje(proje_adi).gorev_al(hesap)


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
