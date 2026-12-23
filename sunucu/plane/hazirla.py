# SPDX-License-Identifier: MIT
"""Prepares an empty Plane for the Agentix queue. Runs inside Plane's api container:

    docker compose -p mo-plane exec -T -e PLANE_DAVET=<owner e-mail> api python manage.py shell < hazirla.py

1. A bot user for the worker. It has no password and cannot sign in.
2. The "agentix" workspace with the bot as administrator.
3. One API key for the bot. The last output line is "ANAHTAR=<key>".
   Send that line straight into a private file. Never show it on screen.
4. An invitation for the owner's e-mail. The owner accepts it after signing in.
   When the owner already has an account, the owner joins the workspace and
   every project at once. So run this again after the owner signs up.

A second run changes nothing and prints the same key. The projects and tasks
come later through the API (sunucu/temporal/isci/plane_aktar.py).
"""
import os
import secrets

from plane.db.models import APIToken, Project, ProjectMember, User, Workspace, WorkspaceMember, WorkspaceMemberInvite

BOT_EPOSTA = "agentix-isci@agentix.invalid"
ALAN = "agentix"
YONETICI = 20

bot, yeni = User.objects.get_or_create(
    email=BOT_EPOSTA,
    defaults={"username": "agentix-isci", "first_name": "Agentix", "last_name": "İşçi",
              "display_name": "agentix-isci", "is_bot": True, "bot_type": "agentix"},
)
if yeni:
    bot.set_unusable_password()
    bot.save()

alan, _ = Workspace.objects.get_or_create(slug=ALAN, defaults={"name": "Agentix", "owner": bot})
WorkspaceMember.objects.get_or_create(workspace=alan, member=bot, defaults={"role": YONETICI})

anahtar = APIToken.objects.filter(user=bot, workspace=alan, label="agentix-isci", is_active=True).first()
if anahtar is None:
    anahtar = APIToken.objects.create(user=bot, workspace=alan, label="agentix-isci", user_type=1,
                                      description="Agentix kuyruk işçisi")

davet = os.environ.get("PLANE_DAVET", "").strip().lower()
sahip = User.objects.filter(email=davet).first() if davet else None
if sahip is not None:
    WorkspaceMember.objects.get_or_create(workspace=alan, member=sahip, defaults={"role": YONETICI})
    for proje in Project.objects.filter(workspace=alan):
        ProjectMember.objects.get_or_create(project=proje, member=sahip,
                                            defaults={"role": YONETICI, "workspace": alan})
    WorkspaceMemberInvite.objects.filter(workspace=alan, email=davet).delete()
elif davet:
    WorkspaceMemberInvite.objects.get_or_create(
        workspace=alan, email=davet, defaults={"role": YONETICI, "token": secrets.token_urlsafe(32)})

print("ANAHTAR=" + anahtar.token)
