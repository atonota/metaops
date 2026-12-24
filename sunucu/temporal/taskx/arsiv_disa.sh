#!/bin/sh
# SPDX-License-Identifier: MIT
# TaskX takvimi için Plane arşivini dosyaya yazar.
# Plane'in açık API'si arşivdeki görevleri vermez. Bu yüzden döküm Plane'in kendi kabuğuyla alınır.
# Betiği b3d'de elle çalıştırın. Görev arşivledikten sonra yeniden çalıştırın. Betik zamanlanmaz.
#   sh arsiv_disa.sh [/opt/mo-temporal/arsiv.json]
set -eu
HEDEF=${1:-/opt/mo-temporal/arsiv.json}
PLANE_API=${PLANE_API:-mo-plane-api-1}
GECICI=$(mktemp "$HEDEF.XXXXXX")
trap 'rm -f "$GECICI"' EXIT

docker exec -i "$PLANE_API" python manage.py shell -c '
import json
from plane.db.models import Issue
q = Issue.objects.filter(workspace__slug="agentix", archived_at__isnull=False, deleted_at__isnull=True,
                         external_source__in=("agentix-urun", "idpass-release")).select_related("project")
r = [{"kimlik": "ID-P%s" % i.sequence_id if i.external_source == "idpass-release" else i.external_id, "proje": i.project.name,
      "bitti": i.completed_at.isoformat() if i.completed_at else None, "arsiv": str(i.archived_at)} for i in q]
print("ARSIV=" + json.dumps(r, ensure_ascii=False))
' | sed -n 's/^ARSIV=//p' > "$GECICI"

python3 -I -c 'import json, sys; v = json.load(open(sys.argv[1])); assert isinstance(v, list); print(len(v), "arşiv kaydı")' "$GECICI"
chmod 644 "$GECICI"
mv "$GECICI" "$HEDEF"
trap - EXIT
