# Kimlik yaması: dal güncellemesi ve birleştirme commit'i bot yazarlı olmaz (kural 27 Kasım 2026).
# ProPR çekirdeği iki kopyadır: dist/packages/core/src ve packages/core/dist. İkisi de yamalanır.
FROM propr-app-mergiraf:aja7165
LABEL org.atonota.kimlik-yamasi=2
COPY kimlikliBirlestirme.js /usr/src/app/dist/packages/core/src/webhook/kimlikliBirlestirme.js
COPY autoMergeUpToDate.js /usr/src/app/dist/packages/core/src/webhook/autoMergeUpToDate.js
COPY checkRunHelpers.js /usr/src/app/dist/packages/core/src/webhook/checkRunHelpers.js
COPY kimlikliBirlestirme.js /usr/src/app/packages/core/dist/webhook/kimlikliBirlestirme.js
COPY autoMergeUpToDate.js /usr/src/app/packages/core/dist/webhook/autoMergeUpToDate.js
COPY checkRunHelpers.js /usr/src/app/packages/core/dist/webhook/checkRunHelpers.js
