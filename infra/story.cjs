// Two independent port-443 NLBs share a CA bundle and an HTTP target host.
const fs = require("node:fs");
const path = require("node:path");
const cdk = require("aws-cdk-lib");
const { CfnInclude } = require("aws-cdk-lib/cloudformation-include");
const story = require("../lab/story.json");

const scene = process.argv[2] || "opening";
const run = process.env.PIEPASS_RUN || "pie-preview";
const beat = story.scenes.find(row => row.id === scene);
if (!beat ||
    !/^pie-(preview|[0-9a-f]{10})$/.test(run)) throw Error("Invalid scene or run");
const outdir = process.env.PIEPASS_OUT || path.join(".lab/synth/story", scene);
const app = new cdk.App({ outdir });
function stack(id, name) {
  return new cdk.Stack(app, id, { stackName: name, synthesizer: new cdk.BootstraplessSynthesizer() });
}
const base = stack("Fair", run);
const fair = new CfnInclude(base, "Resources", { templateFile: path.join(__dirname, "fair.yml") });
const security = fair.getResource("DoorGuard");
security.addPropertyOverride("SecurityGroupIngress", [
  { IpProtocol: "tcp", FromPort: 443, ToPort: 443, CidrIp: { Ref: "VisitorCidr" } }
]);
const backend = fs.readFileSync(path.join(__dirname, "story-backend.py"), "utf8");
const boot = `#!/bin/bash
set -eu
cat > /usr/local/bin/pie-receipts.py <<'PY'
${backend.trimEnd()}
PY
cat > /etc/systemd/system/pie@.service <<'UNIT'
[Unit]
Description=Proof of Crust receipts on %i
After=network.target
[Service]
User=nobody
ExecStart=/usr/bin/python3 /usr/local/bin/pie-receipts.py %i
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now pie@8081 pie@8082
`;
fair.getResource("Counter").addPropertyOverride("UserData", { "Fn::Base64": boot });
for (const [key, resource] of [["Subnet", "Lane"], ["Guard", "DoorGuard"]]) {
  new cdk.CfnOutput(base, key, {value: fair.getResource(resource).ref});
}
const doors = stack("Doors", run + "-story");
function parameter(name, type = "String") {
  return new cdk.CfnParameter(doors, name, { type }).valueAsString;
}
const runId = parameter("FairRun");
const expiry = parameter("LabExpiry");
const vpc = parameter("Vpc", "AWS::EC2::VPC::Id");
const target = parameter("Target", "AWS::EC2::Instance::Id");
const subnet = parameter("Subnet", "AWS::EC2::Subnet::Id");
const guard = parameter("Guard", "AWS::EC2::SecurityGroup::Id");
const bucket = parameter("Bucket");
const tags = [{Key: "lab", Value: "nlb-mtls"}, {Key: "FairRun", Value: runId},
              {Key: "lab-expires-at", Value: expiry}];
function resource(name, type, properties) {
  const item = new cdk.CfnResource(doors, name, {
    type: "AWS::ElasticLoadBalancingV2::" + type, properties: { ...properties, Tags: tags }
  });
  item.overrideLogicalId(name);
  new cdk.CfnOutput(doors, name + "Arn", { value: item.ref });
  return item;
}
const counter = resource("Shopcounter", "LoadBalancer", {
  Name: runId + "-counter", Type: "network", Scheme: "internet-facing",
  Subnets: [subnet], SecurityGroups: [guard]
});
new cdk.CfnOutput(doors, "ShopcounterHost", { value: counter.getAtt("DNSName").toString() });
resource("Store", "TrustStore", {
  Name: runId + "-shared", CaCertificatesBundleS3Bucket: bucket, CaCertificatesBundleS3Key: "shared.pem"
});
for (const [name, port] of [["Kitchen", 8081], ["Shopcounter", 8082]]) {
  resource(name + "Group", "TargetGroup", {
    Name: runId + (name === "Kitchen" ? "-kitchen" : "-counter"),
    VpcId: vpc, Protocol: "TCP", Port: port,
    HealthCheckProtocol: "HTTP", HealthCheckPath: "/healthz", Targets: [{Id: target}]
  });
}
app.synth();

for (const door of ["Kitchen", "Shopcounter"]) {
  const scoped = door === "Kitchen" && beat.filtered;
  const filters = scoped ? story.kitchen_filters.map(rule => ({...rule, Action: "accept"})) : [];
  const request = {
    LoadBalancerArn: "<Nlb>", Protocol: "TLS", Port: 443,
    SslPolicy: "ELBSecurityPolicy-TLS13-1-3-2021-06",
    Certificates: [{ CertificateArn: "<Certificate>" }],
    DefaultActions: [{ Type: "forward", TargetGroupArn: "<Group>" }],
    MutualAuthentication: { Mode: "verify", TrustStoreArn: "<Store>", ClientCertificateIdentityFilters: filters }
  };
  fs.writeFileSync(path.join(outdir, door + ".listener.json"), JSON.stringify(request, null, 2) + "\n");
}
console.log("Synthesized Proof of Crust " + scene + " in " + outdir);
