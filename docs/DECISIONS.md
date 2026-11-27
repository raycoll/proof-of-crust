# Design decisions

**Two doors at Proof of Crust.** Both NLBs listen on TLS port 443 and share a trust store containing the bakery and orchard CAs. Each door has its own server certificate, target group and HTTP route. The client verifies the door with `proof-of-crust/doors/ca.pem`. Fresh story fixtures name this issuer `Proof of Crust Door CA`. Existing fixtures expose their original public CA certificate at the same path. The kitchen adds two URI SAN accept rules. CRL registration affects both doors. The orchard cart gets `CN=apple-cart` and Pip gets `CN=pip-oven`. Both issuers may assign serial `1000`. The issuing CA scopes the revocation, and the CRL identifies its signing key through its Authority Key Identifier. The presenter operates the listeners offstage. The optional turtle introduces a third, untrusted issuer without adding a door or a trust-store entry.

**Local evidence and cloud evidence.** `piepass story` prints the underlying OpenSSL connection and the actual HTTP response or TLS failure. The deck reserves observed AWS outcomes for a capture against the same topology. A matching log entry can explain a TLS decision. The client response establishes which backend route answered.

The two-door rehearsal runs a rustls server with an authenticated-client verifier and URI SAN accept rules. The OpenSSL client must receive a peer TLS access-denied alert with no HTTP bytes for the filter-refusal case. A wrong route on an admitted connection still returns an HTTP response.

## Original five-scene design

**Each baker has a workload identity.** Pip and Fern hold different keys, subjects, URI SANs, and serials. An early-shift exact CN rule admits Pip. A URI prefix then admits both oven workloads. The CRL lets the bakery retire Pip’s serial while Fern continues working. The Pincher resolves to Pip’s certificate and key on disk.

**One fair, two authorities.** The kitchen trusts the bakery CA. The hatch trusts the orchard CA and requires the delivery cart’s exact URI. The cart carries Pip’s CN, which makes its opening refusal a test of issuer trust. An issuer trusted by the hatch controls who can obtain a matching orchard certificate.

**Shared scene definitions.** The Rust runner reads probe expectations from the scene catalog. The Python stand-in and CDK app consume the same filter definitions. Local TLS enforces client trust and revocation. The stand-in reads the authenticated identity at HTTP request time and returns a distinctive 403 on filter refusal. AWS applies its configured filter and revocation checks at listener admission. [AWS NLB identity filters](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/client-certificate-filters.html)

**A fresh connection for every receipt.** Each Rust actor builds a fresh rustls connection, verifies the selected door’s DNS SAN (kitchen.bakery or hatch.bakery) and inspects the actual response. The single-AZ NLB sends traffic to two ports on one private-addressed instance. The lab measures the requests it actually makes. Convergence across zones and behavior of existing sessions would require separate experiments.

## AWS run ownership and cost

The managed Opening Bell command pins the account, region and assumed role before creation. It tags stacks, listeners and ACM imports with `lab=nlb-mtls`, `FairRun` and `lab-expires-at`. Stack tags identify the run. On teardown, Pie records physical resource IDs from the stack, listeners and instance attachments. It checks those IDs through the service APIs after deletion. It also checks stack names, the tag index and ACM imports by tag, which gives recovery a starting point after local state is lost. Discovery also reads CloudFormation and EC2 independently of the tagging index. Recovery rechecks native ownership before terminating an instance that outlived the stack, and checks attachment state before removing an available volume. Attached volumes and resources with conflicting ownership remain visible for inspection. The NLB, trust stores, and target groups have run-derived names and explicit ownership tags. If the stack records are gone, recovery can look up those ELB resources by name, verify the owner of the load balancer and each of its listeners, and remove the owned resources in dependency order.

The lab uses a single-AZ NLB, a small EC2 instance in standard CPU-credit mode, its boot volume, and a small S3 bucket. A one-hour rehearsal lease bounds how long a healthy presenter process runs the scene. AWS can continue billing while teardown runs or if the presenter loses credentials or connectivity. Account-wide budget alerts are a separate signal.

The shared account inventory can reuse `lab=nlb-mtls`, `FairRun`, and `lab-expires-at`. Service reads for CloudFormation stacks, trust stores, target groups and ACM imports add coverage where the tag index is incomplete. The lab keeps its writes and cleanup local to the selected run.

The bundle bucket name is derived from the account, region, and run, so verification can query S3 directly after losing the stack record. Stackless recovery checks the expected account and ownership tags. It removes only the known bundle keys from an unversioned bucket. Unexpected objects or versioning require inspection.

The managed AWS teardown checks ownership of the NLB and its listeners, then disassociates the trust stores with `Mode=off` and deletes the listeners and NLB before deleting the door stacks. A failed door stack deletion is reported after cleanup of the remaining base resources is attempted. In the live sandbox, deleting just the listener left its trust store associated with the NLB. The stack deletion must wait for that association to clear.

The managed AWS probe records the HTTP status and body, or how the TLS connection ended without HTTP. A close notification can carry no policy reason. A confirmed refusal requires one matching listener log with the expected failure. Recall also requires Fern’s healthy receipt. [AWS NLB mTLS walkthrough](https://aws.amazon.com/blogs/networking-and-content-delivery/introducing-mtls-for-network-load-balancer/)

Tag records can outlive the resource. The inventory checks the service API before listing a discovered resource as active.

## Two-door TLS profile

Each door negotiates TLS 1.3 with the caller. Fresh fixtures use a distinct ECDSA P-384 key per issuer, door and badge. The issuers sign certificates and CRLs with SHA-384. Existing runs keep their keys and serials. Historical NLB records retain their negotiated protocol and cipher. [NLB certificate requirements](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/mutual-authentication.html) · [Server certificates](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/tls-listener-certificates.html) · [NLB security policies](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/describe-ssl-policies.html)
