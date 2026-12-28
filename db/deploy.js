// Builds VCAP_SERVICES from the mounted binding (/etc/hdi/<key> files) and runs @sap/hdi-deploy.
// Secrets stay in the environment of the child process and are never printed.
const fs = require("fs");
const { spawnSync } = require("child_process");
const keys = ["host", "port", "schema", "user", "password", "hdi_user", "hdi_password", "certificate"];
const credentials = Object.fromEntries(keys.map((k) => [k, fs.readFileSync(`/etc/hdi/${k}`, "utf8")]));
const env = {
  ...process.env,
  TARGET_CONTAINER: "hdi",
  VCAP_SERVICES: JSON.stringify({ hana: [{ name: "hdi", label: "hana", tags: ["hana"], credentials }] }),
};
const r = spawnSync("node", ["node_modules/@sap/hdi-deploy/deploy.js", "--root", "/work"], { env, stdio: "inherit" });
process.exit(r.status ?? 1);
