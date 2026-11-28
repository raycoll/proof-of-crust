# Proof of Crust at the winter fair

The village clerk was counting lampposts when Ribbon came out of the kitchen with an empty spool. The shop counter keeps the string. Open `docs/present.html` from a local checkout to follow the inquiry. To rehearse on your own machine, follow the [local terminal walkthrough](LOCAL.md) or run these commands from the repository root.

```bash
cargo build --locked
piepass() { ./target/debug/piepass "$@"; }
piepass story
```

## The two doors

<img src="../art/village-matinee-shop.jpg" width="620" alt="The left red door leads to Ribbon’s wrapping counter. Through the kitchen window beside the right door, the clerk can count six pies.">

<details><summary>Meet the fair at work</summary>

<img src="../art/fair-at-work.jpg" width="420" alt="Pip lights the oven, Fern racks the pies, Ribbon ties a parcel and the hare checks an apple. The Pie Pincher watches the kitchen through a closed window. The cookie courier packs a biscuit tin.">

</details>

**Shop counter.** During the holiday rush, Ribbon comes here for wrapping string. Both the Proof of Crust CA and the sister orchard CA can issue badges for this door. Each caller also proves possession of its own private key. The server certificate names `shopcounter.bakery`.

**Kitchen.** Pip keeps the star-crusted pies here until the whole town gathers for the feast. The kitchen starts with the same two issuers. Its server certificate names `kitchen.bakery`. The shop counter and kitchen are separate NLBs on port 443 in the AWS design. Locally, OpenSSL connects to temporary loopback ports while sending and verifying the corresponding door name. The client uses `-CAfile proof-of-crust/doors/ca.pem` to verify the door it reached. The door uses `shared.pem` to verify the badge the client presents. Both paths are relative to the run’s PKI directory. New fixtures use ECDSA P-384 keys for issuers, doors and badges, with SHA-384 signatures on certificates and recall lists. The two-door show uses TLS 1.3 on each client connection.

### Which CAs can issue a badge?

The shop counter and kitchen each have a listener setup page. Read the creation command and its response, then open the listener settings for that door to see the verification mode, trust-store association and initial filters. In a deployed sandbox, the following command counts the CAs in the shared trust store (`$store`).

```bash
aws elbv2 describe-trust-stores --trust-store-arns "$store" \
  --query 'TrustStores[0].NumberOfCaCertificates' --output text
```

The opening design expects two CAs. Read the names from the local rehearsal bundle after `piepass story opening`.

```bash
openssl crl2pkcs7 -nocrl -certfile .lab/story/pki/shared.pem | openssl pkcs7 -print_certs -noout
```

The local PEM lists `Proof of Crust CA` and `Fair orchard CA`. The AWS trust-store page also shows the issuers from the PEM uploaded for the recorded run. In a deployed fair, `aws elbv2 get-trust-store-ca-certificates-bundle` returns a download location for the registered PEM. [AWS trust-store description](https://docs.aws.amazon.com/cli/latest/reference/elbv2/describe-trust-stores.html) · [AWS CA bundle retrieval](https://docs.aws.amazon.com/cli/latest/reference/elbv2/get-trust-store-ca-certificates-bundle.html)

| Beat | Play it | Watch for |
|---|---|---|
| Opening bell | `piepass story opening` | Pip gets pies. Ribbon gets string. Both doors trust the same two CAs. |
| Ribbon takes the wrong door | `piepass story wrong-door` | The kitchen returns HTTP 404 for Ribbon’s `GET /string`. Its backend heard the request. |
| The presenter changes kitchen admission | `piepass story job-check` | The oven URI prefix admits both bakers. Ribbon fails at the kitchen and still gets string at the counter. |
| The hare rolls in the apples | `piepass story delivery` | A certificate from the orchard issuer matches the kitchen’s exact cart URI rule. The hare gets the kitchen receipt. |
| Pip reports the loss before dawn | `piepass story recall` | The crow has Pip’s original credential. After the signed recall its kitchen and counter knocks fail. Fern’s fresh kitchen receipt is the healthy control. The orchard’s same-serial cart still gets in. |
| Lab exercise in issuer trust | `piepass story turtle` | Inspect the cookie factory’s CA and client certificate. The turtle fails at the counter. Ribbon succeeds there with the same request. |

The presenter operates the doors. Pip reports the loss, the CA signs the recall list, and Fern goes to work. The crow sleeps through the policy change.

**Read a badge.** The walkthrough introduces the certificates carried by Pip, Fern, Ribbon and the orchard hare. The OpenSSL output identifies its subject, issuer, serial and URI SAN. From `.lab/story/pki`, inspect Pip’s `CN=pip-oven` and the cart’s `CN=apple-cart` on newly issued badges. Each issuer starts its own serial sequence at `1000`. The recorded orchard certificate and both accepted cart connections show `CN=apple-cart`.

```bash
openssl x509 -in apple.pem -noout -subject -issuer -serial -ext subjectAltName
openssl x509 -in cart.pem -noout -subject -issuer -serial -ext subjectAltName
openssl x509 -in bakery/ca.pem -noout -subject -ext basicConstraints
openssl x509 -in orchard/ca.pem -noout -subject -ext basicConstraints
```

The two kitchen accept rules are alternatives. A prefix of `spiffe://bakery/oven/` covers Pip and Fern. An exact match on `spiffe://orchard/fair/apple-cart` admits the cart. These lab-issued URI SANs illustrate SPIFFE-style workload names. Both CAs in the shared bundle must be trusted to issue appropriate names. This listener configuration does not bind a URI namespace to a particular issuer. SPIRE registration, attestation and SPIFFE federation are outside this demonstration. [SPIFFE concepts](https://spiffe.io/docs/latest/spiffe-about/spiffe-concepts/) · [AWS filter matching](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/client-certificate-filters.html)

**Read a knock.** A 200 with the exact receipt identifies the backend that answered. The deliberate 404 proves the initial wrong-door request reached the kitchen. In the two-door show, the local kitchen returns TLS alert 49 (access_denied) for a filter miss before it reads HTTP. During an AWS refusal, OpenSSL can see a TLS alert, a close notification, or an empty connection. Record what the client saw. Confirm the cause only when that fresh attempt produced no HTTP response and one matching NLB record gives the expected verification failure. A timeout, failed server identity check, missing log or failed healthy control leaves the result inconclusive. [AWS NLB access log fields](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/load-balancer-access-logs.html)

### Present the AWS run

Use the arrow keys to advance when the audience is ready. Each page carries one picture, one speaker’s cue, or one technical action. A terminal plays the command followed by its captured output and waits. Use **Static version** to read at your own pace.

The “arithmetic” at the brass reader is proof of possession. In TLS 1.3 the client uses its private key to sign a value derived from that connection’s handshake transcript. The kitchen listener verifies the signature with the public key in Pip’s certificate. Watch Pip receive the kitchen’s HTTP 200 with a pie receipt. Choose **Access log →** for the matching NLB line and its highlighted `tls_verify_status`. Then Ribbon presents her bow at the shop counter and receives a spool of string. Addresses and AWS resource identifiers are masked.

At dawn the crow presents Pip’s revoked credential at the kitchen. OpenSSL receives no HTTP response and the NLB records `Failed:ClientCertCrlHit`. Fern’s picture introduces a separate arrival. Her own kitchen connection returns a pie receipt. The walkthrough ends at the village hall. **Explore the lab** opens the guide, where you can compare the cookie courier with Ribbon at the counter and check the orchard cart after Pip’s same-numbered certificate was revoked. [Local lab guide](LOCAL.md)

Use `npm ci` and `piepass infra synth-story job-check` to generate both CloudFormation templates and the listener inputs offline. Both listeners reference the same store. The two-door capture includes 16 matched records. After the filter change, the kitchen returned HTTP on 8 earlier attempts with Ribbon’s credential before the confirmed refusal. After CRL registration, the kitchen returned HTTP on 7 earlier attempts with Pip’s credential before the confirmed refusal. The original lab has a separate capture later in this guide.

## Capture the two-door show on AWS

For a separately authorized sandbox run, set `PROFILE`, `ACCOUNT`, `REGION`, `ROLE` and the presenter’s public IPv4 `CIDR` (/32) in the shell. The runner checks the assumed role and records the run ID. Its base stack provisions the kitchen NLB, network, bucket and target host. The second stack provisions the counter NLB, shared trust store and both target groups. The sandbox operator needs `s3:PutObject`, `s3:GetObject` and `s3:DeleteObject` on the run bucket’s `shared.pem` object. This PEM contains both issuing CAs. The runner imports both server certificates into ACM and configures both TLS listeners. The target ports are 8081 (kitchen) and 8082 (counter).

```bash
fairctl() {
  python3 scripts/fairctl --profile "$PROFILE" --account "$ACCOUNT" \
    --region "$REGION" --role "$ROLE" "$@"
}
fairctl story --visitor-cidr "$CIDR" --with-turtle
```

This runs the five story scenes and the cookie courier’s issuer-trust check with fresh badges. For a complete capture, retain the listener creation, description and modification outputs, the cart certificate, the signed bakery CRL, and all 16 probe results with their matched NLB lines. Confirm that both the delivery and the post-revocation cart records carry `CN=apple-cart`. Verify the registered CRL signature and compare its Authority Key Identifier with the bakery CA’s Subject Key Identifier before refreshing the illustrated evidence.

Before starting, check that the operator can read, set and remove the new run bucket’s policy (`s3:GetBucketPolicy`, `s3:PutBucketPolicy`, `s3:DeleteBucketPolicy`). The recorder reads and deletes delivered objects under `tls-probe/`. Enabling and disabling NLB log delivery also requires `logs:CreateLogDelivery` and `logs:DeleteLogDelivery` in the selected region. Each run creates a new bucket, so a grant for an earlier bucket covers only that earlier run. [CloudWatch Logs permissions](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazoncloudwatchlogs.html)

The managed run enables access logs on both NLBs, applies the kitchen rules, registers the signed CRL and compares the registered bytes with the local copy. Each probe verifies the door hostname and connects to the actual NLB DNS name. On the cards, `$kitchen_host` and `$counter_host` denote those NLB DNS names. `$store`, `$kitchen_nlb`, `$counter_nlb` and the group and listener variables denote the corresponding resource ARNs. OpenSSL file paths on the AWS cards are relative to the private AWS run’s PKI directory. Use the managed runner for repeatable setup and cleanup.

<details><summary>ELBv2 create calls for the two doors</summary>

These calls illustrate the CloudFormation-managed resources and per-door listener inputs in the managed run.

```bash
# ELBv2 equivalents for the resources owned by the two CloudFormation stacks.
aws elbv2 create-load-balancer --name "$FAIR" --type network \
  --scheme internet-facing --subnets "$subnet" --security-groups "$guard" --tags "${aws_tags[@]}"
aws elbv2 create-load-balancer --name "$FAIR-counter" --type network \
  --scheme internet-facing --subnets "$subnet" --security-groups "$guard" --tags "${aws_tags[@]}"
aws elbv2 create-trust-store --name "$FAIR-shared" \
  --ca-certificates-bundle-s3-bucket "$bucket" --ca-certificates-bundle-s3-key shared.pem \
  --tags "${aws_tags[@]}"

# One TLS listener per NLB. Both resolve $store to the same ARN.
aws elbv2 create-listener --load-balancer-arn "$counter_nlb" --protocol TLS --port 443 \
  --ssl-policy ELBSecurityPolicy-TLS13-1-3-2021-06 --certificates "CertificateArn=$counter_cert" \
  --default-actions "Type=forward,TargetGroupArn=$counter_group" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$store,ClientCertificateIdentityFilters=[]" \
  --tags "${aws_tags[@]}"
aws elbv2 create-listener --load-balancer-arn "$kitchen_nlb" --protocol TLS --port 443 \
  --ssl-policy ELBSecurityPolicy-TLS13-1-3-2021-06 --certificates "CertificateArn=$kitchen_cert" \
  --default-actions "Type=forward,TargetGroupArn=$kitchen_group" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$store,ClientCertificateIdentityFilters=[]" \
  --tags "${aws_tags[@]}"
```

</details>

Read the client’s response next to the matching listener log. A successful TLS handshake can lead to a backend 404, as Ribbon shows. The runner matches the NLB identifier, source address, port and isolated time window. Both public listeners use port 443. On policy changes a formerly admitted probe can receive an HTTP response during propagation. Wait for a fresh refused probe and a healthy positive control. Missing or ambiguous evidence leaves the result unverified. The confirmed run-specific raw log lines stay in the ignored `.lab/closed/<run>/evidence/<scene>/matched-lines.log` after successful cleanup.

The one-hour local lease limits rehearsal time. Teardown starts on success, failure or interruption. Charges may continue if credentials expire or cleanup is interrupted. Use the printed run ID and the same pinned account and region to find leftovers, recover, and verify. Both NLBs, listeners, trust store, targets, certificate imports, network and log storage belong to the same run. [Provisioning](../scripts/story-aws) · [Inventory and teardown](../scripts/fairctl)

```bash
fairctl discover
fairctl recover "$RUN" --access-logs
fairctl verify "$RUN"
```

## The five-scene lab

The original lab has a bakery-only kitchen, an orchard-only delivery hatch, and a crow who tries the badge before recall. Use its five independently reproducible scenes to explore the exact CN filter and separate trust stores. Its AWS operator runbook and log observations apply to that layout.

By lantern lighting, every pie at Holly & Crust needs a ribbon. Pip lights the ovens, Fern takes the second shift, and an orchard cart brings the last crate of apples. The bakery has a kitchen door and a delivery hatch. Which badge will open which door?

Play from the checkout root with Bash, stable Rust 1.89+, OpenSSL 3+ and Python 3 with TLS 1.3.

```bash
cargo build --locked
piepass() { ./target/debug/piepass "$@"; }
piepass pki init
piepass rehearse
```

**The village map.** For each local knock, `piepass` connects to a loopback port and verifies either `kitchen.bakery` or `hatch.bakery` against the lab server CA. Each door has its own certificate. An admitted caller sends `GET /pies` to the kitchen or `GET /deliveries` to the hatch. The rehearsal requires HTTP 200 and the exact receipt for that endpoint. AWS checks backend readiness separately at `/healthz`. This name override lasts for one connection and needs no DNS or system trust changes. On AWS, the same names identify listeners on one NLB, at ports 443 and 8443.

`piepass probe SCENE ACTOR DOOR` opens a fresh local connection and prints the actual OpenSSL command, HTTP response or TLS alert. A raw probe preserves OpenSSL’s exit status, so read the HTTP status and receipt as well. A scene run checks all the outcomes. Each card pairs observed loopback evidence with the AWS operation a sandbox presenter would apply. The loopback server returns HTTP 403 for an identity-filter miss after TLS authentication. An NLB enforces the filter during TLS admission. Use the [operator runbook](#aws-operator-runbook) for AWS setup and replay.

### What to show for each knock

Show the **data path** first. Run the probe and show the exact receipt or the client’s TLS failure. Then show the matching **NLB access log** `tls_verify_status` when a live AWS capture is available. The receipt proves the backend answered at the intended door. The log records the listener’s TLS decision. [NLB access log fields and reason codes](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/load-balancer-access-logs.html)

AWS delivers access logs in batches on a best-effort basis. Match by listener, client endpoint and connection start time. Run probes one at a time and record their windows. Pip and the cart share both CN and serial across their two issuers, so those fields alone cannot identify the knock. Mark a missing or ambiguously matched record as inconclusive. Publish only the actor, door and matched verification status. Keep the original records private.

<details>
<summary>Inside one knock</summary>

From the generated PKI directory, the raw probe sends this request. `$SOCKET` is the loopback address and port printed by `piepass probe` for this knock.

```bash
printf 'GET /pies HTTP/1.0\r\nHost: kitchen.bakery\r\nConnection: close\r\n\r\n' |
  openssl s_client -connect "$SOCKET" -servername kitchen.bakery \
    -verify_hostname kitchen.bakery -verify_return_error -CAfile server/ca.pem \
    -cert spruce.pem -key spruce.key -quiet -ignore_unexpected_eof
```

</details>

## 1. Opening bell · trust the issuer

![Pip and Fern hold up their badges.](../art/opening.jpg)

*Ribbon carries the first spool inside. The apple cart rolls up behind Pip with the same name on its badge. Who signed it?*

**AWS preview · `piepass scene opening --aws`.** The kitchen stack supplies the trust store and target group. Its CA bundle is the bakery PEM uploaded during setup.

```bash
KSTORE=$(output "$FAIR-kitchen" Store)
KGROUP=$(output "$FAIR-kitchen" Group)
KITCHEN=$(aws elbv2 create-listener --load-balancer-arn "$NLB" --protocol TLS --port 443 \
  --ssl-policy ELBSecurityPolicy-TLS13-1-2-2021-06 --certificates "CertificateArn=$KITCHEN_CERT" \
  --default-actions "Type=forward,TargetGroupArn=$KGROUP" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$KSTORE,ClientCertificateIdentityFilters=[]" \
  --query 'Listeners[0].ListenerArn' --output text)
```

**Data path · local.** Both CAs report `CA:TRUE, pathlen:0`. Pip and the cart both report `CN=pip-oven` and serial `1000`. The issuer fields differ, `CN=Fair bakery CA` and `CN=Fair orchard CA`. The local cart probe returned TLS alert `unknown ca`.

```bash
openssl x509 -in .lab/local/pki/bakery/ca.pem -noout -subject -ext basicConstraints
piepass badge pip
piepass badge cart
piepass probe opening pip kitchen       # HTTP/1.0 200 OK
piepass probe opening cart kitchen      # TLS alert: unknown ca
piepass probe opening visitor kitchen   # TLS alert: certificate required
piepass probe opening ribbon kitchen    # KITCHEN | mince pies on the cooling rack
```

**Client results through the kitchen NLB.** In the logged Opening Bell rehearsal, Pip and Ribbon received HTTP 200 and the exact kitchen receipt. The visitor and orchard cart got no receipt.

**From the NLB access logs.** Pip at the kitchen `Success`. Visitor at the kitchen `Failed:ClientCertMissing`. Cart at the kitchen `Failed:ClientCertUntrusted`. Ribbon at the kitchen `Success`. HTTP 200 and the exact receipt confirmed Pip at the kitchen, Ribbon at the kitchen.


## 2. Early shift · match the subject CN

![Ribbon arrives at the kitchen with a spool of ribbon.](../art/ribbons.jpg)

*Only Pip is on the dawn slate. Fern tucks her spruce badge back into her apron. She’ll need it when the second tray is due.*

**AWS preview · `piepass scene early-shift --aws`.** Replace the empty filter list with one exact CN rule.

```bash
aws elbv2 modify-listener --listener-arn "$KITCHEN" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$KSTORE,ClientCertificateIdentityFilters=[{Field=subject-cn,Action=accept,MatchType=exact,Value=pip-oven}]"
```

**Data path · local.** OpenSSL reports `CN=pip-oven` for Pip, `CN=fern-oven` for Fern and `CN=gift-wrap` for Ribbon. All three have the bakery issuer. The local probes returned HTTP 200 for Pip and 403 for Fern and Ribbon.

```bash
piepass badge fern
piepass probe early-shift pip kitchen     # HTTP/1.0 200 OK
piepass probe early-shift fern kitchen    # HTTP/1.0 403 Forbidden
piepass probe early-shift ribbon kitchen  # HTTP/1.0 403 Forbidden
```

**From the NLB access logs.** Pip at the kitchen `Success`. Fern at the kitchen `Failed:CertificateFilterNoMatch`. Ribbon at the kitchen `Failed:CertificateFilterNoMatch`. HTTP 200 and the exact receipt confirmed Pip at the kitchen. After the update, Fern received 4 kitchen receipts before the verified refusal.

## 3. Oven crew · match a URI SAN prefix

![The bakers compare the apple and spruce badges beside the dough.](../art/opening.jpg)

*Flour dusts the second tray. Fern knocks again with the same spruce badge. This time the bell rings.*

**AWS preview · `piepass scene oven-crew --aws`.** Replace the CN rule with a URI SAN prefix. Multiple rules would act as alternatives. [AWS identity filters](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/client-certificate-filters.html)

```bash
aws elbv2 modify-listener --listener-arn "$KITCHEN" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$KSTORE,ClientCertificateIdentityFilters=[{Field=san-uri,Action=accept,MatchType=prefix,Value=spiffe://bakery/oven/}]"
```

| Leaf | Subject CN | Serial (hex) | URI SAN |
|---|---|---|---|
| Pip | `pip-oven` | `1000` | `spiffe://bakery/oven/pip` |
| Fern | `fern-oven` | `1001` | `spiffe://bakery/oven/fern` |
| Ribbon | `gift-wrap` | `1002` | `spiffe://bakery/gifts` |

**Data path · local.** Fern retried with the same certificate and got `HTTP/1.0 200 OK`.

```bash
piepass probe oven-crew pip kitchen     # KITCHEN | mince pies on the cooling rack
piepass probe oven-crew fern kitchen    # KITCHEN | mince pies on the cooling rack
piepass probe oven-crew ribbon kitchen  # HTTP/1.0 403 Forbidden
```

**From the NLB access logs.** Pip at the kitchen `Success`. Fern at the kitchen `Success`. Ribbon at the kitchen `Failed:CertificateFilterNoMatch`. HTTP 200 and the exact receipt confirmed Pip at the kitchen, Fern at the kitchen.

Read both bakers’ actual CNs and serials. Their URIs share the `spiffe://bakery/oven/` prefix, including the trailing slash. The lab CA issues these SPIFFE-style workload identifiers with OpenSSL. The bakery controls which workloads receive an ID under the oven prefix. SPIRE attestation and federation are outside the lab. [SPIFFE ID specification](https://spiffe.io/docs/latest/spiffe-specs/spiffe-id/) · [SPIFFE authorization example](https://spiffe.io/docs/latest/microservices/envoy-opa/readme/)

## 4. Farmers’ market recall · revoke one leaf serial

![A brass apple falls at the cider stall as the magpie watches.](../art/cider-stall.jpg)

*The brass apple falls beside the cider stall. A magpie picks it up, earns a kitchen receipt, and spots another tray cooling. By the time the Pie Pincher returns, Fern has written Pip’s badge number on the recall list.*

These earlier editions show the local rehearsal and predate the AWS recording. [Play the illustrated recall (59-second MP4)](../art/the-lost-badge.mp4) · [Read the four-page picture book (PDF)](../art/the-lost-badge.pdf)

**Data path · before recall.** The Pincher uses Pip’s credential. Fern provides a healthy control.

```bash
piepass badge pincher
piepass probe oven-crew pincher kitchen  # KITCHEN | mince pies on the cooling rack
piepass probe oven-crew fern kitchen     # HTTP/1.0 200 OK
```

**AWS preview · `piepass scene recall --aws`.** Sign the CRL, upload it and register it with the kitchen trust store. The CLI verifies the baseline before applying the change.

```bash
PIEPASS_STATE=.lab/aws bash scripts/pki revoke
aws s3 cp .lab/aws/pki/bakery.crl.pem "s3://$BUCKET/bakery.crl.pem"
aws elbv2 add-trust-store-revocations --trust-store-arn "$KSTORE" \
  --revocation-contents "RevocationType=CRL,S3Bucket=$BUCKET,S3Key=bakery.crl.pem" \
  --query 'TrustStoreRevocations[].RevocationId'
```

**Data path · after recall.** Show the signed list and repeat the attempts.

```bash
piepass scene recall
PKI=.lab/local/pki
openssl crl -in "$PKI/bakery.crl.pem" -noout -verify -CAfile "$PKI/bakery/ca.pem"
openssl crl -in "$PKI/bakery.crl.pem" -noout -text |
  awk '/Issuer:|Serial Number:|Key Compromise/'
piepass probe recall pincher kitchen    # Refused after enforcement. Exact same cert and key.
piepass probe recall fern kitchen       # Kitchen receipt. Fern’s serial is absent from the CRL.
```

The CRL signature verified against the bakery CA. OpenSSL printed `Serial Number: 1000` and `Key Compromise`. The local repeat probe returned TLS alert `certificate revoked` for Pip’s credential and `HTTP/1.0 200 OK` for Fern. If Fern fails too, the comparison is inconclusive. The card tests fresh connections. [AWS revocation configuration](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/configure-mutual-authentication.html)

**From the NLB access logs.** Pincher at the kitchen `Failed:ClientCertCrlHit`. Fern at the kitchen `Success`. HTTP 200 and the exact receipt confirmed Fern at the kitchen. Before recall, both the Pincher and Fern received kitchen receipts. After the update, Pincher received 4 kitchen receipts before the verified refusal.

## 5. Last delivery · trust the partner and match one URI

![An orchard courier passes apples through a lit hatch.](../art/delivery.jpg)

*The cart from the morning queue returns. Fern swings up the little shutter. In come the apples, and the last pies are ready for the lanterns.*

**AWS preview · `piepass scene delivery --aws`.** The hatch stack supplies a separate trust store containing the orchard CA and a separate target group.

```bash
HSTORE=$(output "$FAIR-hatch" Store)
HGROUP=$(output "$FAIR-hatch" Group)
aws elbv2 create-listener --load-balancer-arn "$NLB" --protocol TLS --port 8443 \
  --ssl-policy ELBSecurityPolicy-TLS13-1-2-2021-06 --certificates "CertificateArn=$HATCH_CERT" \
  --default-actions "Type=forward,TargetGroupArn=$HGROUP" \
  --mutual-authentication "Mode=verify,TrustStoreArn=$HSTORE,ClientCertificateIdentityFilters=[{Field=san-uri,Action=accept,MatchType=exact,Value=spiffe://orchard/fair/apple-cart}]"
```

**Data path · local.** The cart and till both report `issuer=CN=Fair orchard CA`. Their SANs are `spiffe://orchard/fair/apple-cart` and `spiffe://orchard/shop/till`. The hatch returned `HATCH | apples received for the next bake` to the cart and HTTP 403 to the till.

```bash
openssl x509 -in .lab/local/pki/orchard/ca.pem -noout -subject -ext basicConstraints
piepass badge cart
piepass badge till
piepass probe delivery cart hatch       # HATCH | apples received for the next bake
piepass probe delivery till hatch       # HTTP/1.0 403 Forbidden
piepass probe delivery cart kitchen     # TLS alert: unknown ca
piepass probe delivery fern kitchen     # KITCHEN | mince pies on the cooling rack
piepass probe delivery pincher kitchen  # TLS alert: certificate revoked
```

**From the NLB access logs.** Cart at the hatch `Success`. Till at the hatch `Failed:CertificateFilterNoMatch`. Fern at the kitchen `Success`. Cart at the kitchen `Failed:ClientCertUntrusted`. Pincher at the kitchen `Failed:ClientCertCrlHit`. HTTP 200 and the exact receipt confirmed Cart at the hatch, Fern at the kitchen.

## AWS operator runbook

**Preflight.** Use Bash, Node.js 22+, npm, a current AWS CLI v2 whose ELBv2 service model includes client certificate filters, and a sandbox region supporting NLB mTLS. The caller needs CloudFormation, EC2, the public SSM AMI parameter, ELBv2, ACM, and S3 access for the lab. A fresh account may need permission to create the ELB service-linked role. Check the selected account privately. The operator supplies a single public IPv4 egress /32. An NLB, EC2 instance, EBS volume, S3 storage, and public IPv4 address can incur charges until teardown.

**Inspect first.** CDK synthesizes asset-free CloudFormation templates and ELBv2 request JSON with placeholders. Review the implementation in [CDK app](../infra/app.cjs), [AWS calls](../scripts/aws-lab), and [teardown](../scripts/close).

```bash
npm ci
for scene in opening early-shift oven-crew recall delivery; do
  piepass infra synth "$scene"
done
cat .lab/synth/oven-crew/Kitchen.listener.json
aws elbv2 modify-listener --generate-cli-skeleton input | grep ClientCertificateIdentityFilters
```

**Operator scope.** Use a sandbox role whose policy covers the Pie stacks and their resources. A role that can create an ELB trust store may still lack CloudFormation change-set or EC2 instance permissions. The managed command checks the inventory reads before provisioning. Recovery also uses ELB and ACM tag reads, CloudFormation stack-resource listing, S3 bucket-owner checks and EC2 volume reads. Stackless recovery also needs permission to delete owned ELB resources, terminate an owned instance, and delete its available volume. Scope those writes to the lab and run tags. The base stack needs permission to create and remove its network, instance, storage and NLB. Keep write access scoped to Pie’s resources in the selected sandbox.

**Managed Opening Bell.** For the first live rehearsal, supply the sandbox credentials and expected identity explicitly. The command verifies the assumed role and lets Opening Bell run for up to one hour. It begins teardown when the scene finishes, on failure, or on interruption.

```bash
# Set PROFILE, ACCOUNT, REGION, ROLE and CIDR privately.
fairctl() {
  python3 scripts/fairctl --profile "$PROFILE" --account "$ACCOUNT" \
    --region "$REGION" --role "$ROLE" "$@"
}
fairctl opening --visitor-cidr "$CIDR"
```

Each run has a name such as `pie-0123456789`. To check the same account from another authenticated machine, use the same sandbox pin and this checkout.

```bash
fairctl discover
fairctl verify "$RUN"
fairctl recover "$RUN"
```

Discovery is read-only. Recovery operates on the selected run, so use it after its presenter stops or after the deadline passes. An expiry tag is visible from another machine. The local timer requires the presenter process and valid credentials. Keep the run name and any reported remaining resources until verification succeeds. See the [AWS inventory and recovery notes](DECISIONS.md#aws-run-ownership-and-cost).

**Provision and play.** The following commands contact AWS. Use only for an authorized sandbox run.

```bash
read -rp 'Sandbox region: ' REGION
read -rp 'Presenter egress IPv4 /32: ' CIDR
piepass infra up --region "$REGION" --visitor-cidr "$CIDR"
piepass scene opening --aws
piepass scene early-shift --aws
piepass scene oven-crew --aws
piepass scene recall --aws
piepass scene delivery --aws
piepass knock cart hatch --aws
```

The base deploys via `aws cloudformation deploy` from the CDK assembly. It uploads two public CA certificates and imports one lab server certificate per door into ACM. The AWS run has its own disposable PKI under `.lab/aws`. The CLI resolves stack outputs locally, creates or updates the selected listener, and waits with `aws elbv2 wait target-in-service`. The resolved ELBv2 request in `.lab/aws/request.json` is private. The TCP connection uses the NLB DNS name while TLS verifies the server certificate for the selected door.

**Behind the scene cards.** The two CA bundle uploads and ACM imports are in [the provisioner](../scripts/aws-lab). CDK defines each trust store and target group in [the door stack](../infra/door.yml). The card variables stand for stack outputs and saved ACM ARNs. Let `piepass` apply the change once. To inspect a live fair after delivery:

```bash
export AWS_REGION=$(cat .lab/aws/region) AWS_PAGER=""
source scripts/counter
FAIR=$(cat .lab/aws/fair)
HOST=$(cat .lab/aws/host)
NLB=$(output "$FAIR" Nlb)
BUCKET=$(output "$FAIR" Bucket)
KSTORE=$(output "$FAIR-kitchen" Store)
KGROUP=$(output "$FAIR-kitchen" Group)
HSTORE=$(output "$FAIR-hatch" Store)
HGROUP=$(output "$FAIR-hatch" Group)
KITCHEN_CERT=$(cat .lab/aws/kitchen-arn)
HATCH_CERT=$(cat .lab/aws/hatch-arn)
aws elbv2 describe-listeners --load-balancer-arn "$NLB"
aws elbv2 describe-target-health --target-group-arn "$KGROUP"
aws elbv2 describe-target-health --target-group-arn "$HGROUP"
bash scripts/probe .lab/aws/pki "$HOST:443" kitchen.bakery spruce
bash scripts/probe .lab/aws/pki "$HOST:8443" hatch.bakery cart
```

**Resume.** Keep the same checkout and sandbox credentials. Retry `infra up` with the same region and CIDR. A pending scene can be rerun by name. On a recall retry the provisioner retrieves the registered CRL and compares its signed contents with the intended bakery list before recording its ID. The marker is written after the recall baseline and before mutation, so a retry cannot pass off a post-recall knock as the baseline. An already completed current scene reruns only its probes. Earlier scenes are independently replayable locally. Inspect stack events if a deploy fails. A stack stuck in ROLLBACK_COMPLETE can be removed by tearing down this run before starting fresh.

**Interrupted CRL registration.** If a pending recall has no visible ID, inspect `describe-trust-store-revocations` in the saved region and allow for propagation. If the registration was conclusively never created, remove only `.lab/aws/recall-pending` and rerun the recall scene. A registered file with unexpected contents stops the scene for inspection.

**Interrupted ACM import.** The importer marks the operation before sending the request. On retry it finds the certificate by the run’s unique tag and domain. If none is visible, check ACM and pending operations in the same account and region. Once you confirm the import created no certificate, remove only the affected door’s `.lab/aws/kitchen-import-pending` or `.lab/aws/hatch-import-pending` marker and retry. Multiple tag matches need operator review.

**Interpret failures.** The backend receipt distinguishes the hatch from the kitchen. An explicit client-auth TLS alert records a refusal. A timeout, DNS failure, reset, bad server certificate or wrong body is inconclusive from the client alone. AWS can return less detail to a client than the local TLS implementation. The CLI leaves an ambiguous live result unverified. Check the healthy control, target health, network rules, and listener policy. For live TLS evidence, [enable NLB access logs](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/enable-access-logs.html) before the probes and disable delivery before removing the capture destination.

**Strike the set.** Use the same account and region. Teardown removes the two listeners, revocations, door stacks, two tagged ACM certificates, three known S3 objects, and base stack. It waits for each stack deletion. Retry the same command after an interruption. Keep `.lab/aws` until cleanup completes. Afterward, move that closed run directory aside privately or dispose of it before starting another run. Local rehearsal state lives separately in `.lab/local`.

```bash
piepass infra down
```
