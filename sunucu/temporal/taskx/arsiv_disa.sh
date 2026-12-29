#!/bin/sh
# SPDX-License-Identifier: MIT
# TaskX takvimi için Plane arşivini dosyaya yazar.
# Plane'in açık API'si arşivdeki görevleri vermez. Bu yüzden döküm Plane'in kendi kabuğuyla alınır.
# Betiği b3d'de elle çalıştırın. Görev arşivledikten sonra yeniden çalıştırın. Betik zamanlanmaz.
#   sh arsiv_disa.sh [/opt/mo-temporal/arsiv/arsiv.json]
set -eu
HEDEF=${1:-/opt/mo-temporal/arsiv/arsiv.json}
if [ "$HEDEF" = /opt/mo-temporal/arsiv/arsiv.json ]; then
    install -d -m 0755 /opt/mo-temporal/arsiv
fi
PLANE_API=${PLANE_API:-mo-plane-api-1}
GECICI=$(mktemp "$HEDEF.XXXXXX")
trap 'rm -f "$GECICI"' EXIT

docker exec -i "$PLANE_API" python manage.py shell -c '
import json
from plane.db.models import Issue
q = Issue.objects.filter(workspace__slug="agentix", archived_at__isnull=False,
                         deleted_at__isnull=True).select_related("project")
r = []
for i in q:
    prefix = "ID" if i.project.name == "idpass" else i.project.identifier
    if i.external_source == "idpass-release":
        key = "ID-P%s" % i.sequence_id
    elif i.external_source == "agentix-urun" and i.external_id:
        key = i.external_id
    elif not i.external_source and not i.external_id and prefix in ("CC", "CW", "ID"):
        key = "%s-P%s" % (prefix, i.sequence_id)
    else:
        continue
    r.append({"kimlik": key, "proje": i.project.name,
              "bitti": i.completed_at.isoformat() if i.completed_at else None, "arsiv": str(i.archived_at)})
print("ARSIV=" + json.dumps(r, ensure_ascii=False))
' | sed -n 's/^ARSIV=//p' > "$GECICI"

python3 -I -c 'import json, sys; v = json.load(open(sys.argv[1])); assert isinstance(v, list); print(len(v), "arşiv kaydı")' "$GECICI"
chmod 644 "$GECICI"
mv "$GECICI" "$HEDEF"
trap - EXIT
