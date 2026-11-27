// CDK owns infrastructure. ELBv2 listener inputs are materialized alongside
// the stacks so a presenter can inspect and apply each policy independently.
const fs = require("node:fs");
const path = require("node:path");
const cdk = require("aws-cdk-lib");
const { CfnInclude } = require("aws-cdk-lib/cloudformation-include");
const scenes = require("../lab/scenes.json");

const run = process.env.PIEPASS_RUN || "pie-preview";
const scene = scenes.find(row => row.id === (process.env.PIEPASS_SCENE || "delivery"));
if (!scene || !/^pie-(?:preview|[0-9a-f]{10})$/.test(run)) throw Error("Invalid fair or scene");
const outdir = process.env.PIEPASS_OUT || ".lab/cdk.out";
const app = new cdk.App({ outdir });
function stack(id, name, template) {
  const scope = new cdk.Stack(app, id, {
    stackName: name, synthesizer: new cdk.BootstraplessSynthesizer()
  });
  new CfnInclude(scope, "Resources", { templateFile: path.join(__dirname, template) });
}
stack("Fair", run, "fair.yml");
stack("Kitchen", run + "-kitchen", "door.yml");
if (scene.hatch) stack("Hatch", run + "-hatch", "door.yml");
app.synth();

function listener(name, port, rule) {
  const input = {
    LoadBalancerArn: "<Nlb>", Protocol: "TLS", Port: port,
    SslPolicy: "ELBSecurityPolicy-TLS13-1-2-2021-06",
    Certificates: [{ CertificateArn: "<Certificate>" }],
    DefaultActions: [{ Type: "forward", TargetGroupArn: "<Group>" }],
    MutualAuthentication: {
      Mode: "verify", TrustStoreArn: "<Store>",
      ClientCertificateIdentityFilters: rule ? [rule] : []
    }
  };
  fs.writeFileSync(path.join(outdir, name + ".listener.json"), JSON.stringify(input, null, 2) + "\n");
}
listener("Kitchen", 443, scene.kitchen);
if (scene.hatch) listener("Hatch", 8443, scene.hatch);
console.log("Synthesized " + scene.id + " in " + outdir);
