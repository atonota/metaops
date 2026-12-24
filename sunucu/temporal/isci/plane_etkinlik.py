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
def plane_gorev_al(proje_adi, hesap):
    kuyruk.hesaplari_dogrula([hesap], proje_adi)
    return _proje(proje_adi).gorev_al(hesap)


@activity.defn(name="plane_sonuc_yaz")
def plane_sonuc_yaz(proje_adi, plane_id, sonuc, hesap):
    _proje(proje_adi).sonuc_yaz(plane_id, sonuc, hesap)
