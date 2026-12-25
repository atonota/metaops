// IP-B58: 0.1.0 sürüm adayını yalıtılmış bir Docker ağında kurar ve dener.
// Frappe 16, idpass_cloud ve v0.1.0 Keycloak imajı aynı commit'ten gelir.
// Python paketleri önceden indirildi ve özetleri denetlendi. Deneme bitince kaynaklar silinir.
import {copyFile, mkdir, readdir} from 'node:fs/promises'
import {join} from 'node:path'
import {LocalInstall, InstallTrial, formatReport, DockerRuntime} from './idpass/install-trial.mjs'
const HAZIR = new URL('./wheels/', import.meta.url).pathname
const wheels = async (folder) => {
  await mkdir(folder, {recursive: true})
  const names = await readdir(HAZIR)
  for (const n of names) await copyFile(join(HAZIR, n), join(folder, n))
  return names
}
const servers = new LocalInstall(new DockerRuntime(), {
  keycloakImage: 'idpass-aday:v0.1.0', prefix: 'idpass-aday', ports: {id: 18291, site: 18292}, wheels,
})
const report = await new InstallTrial(servers).run()
console.log(formatReport(report))
console.log(JSON.stringify(report))
process.exitCode = report.ok ? 0 : 1
