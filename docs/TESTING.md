# Testing the bakery

Run from the checkout root. Local tests need Rust, Bash, OpenSSL 3+ and Python 3 with TLS 1.3. The infrastructure checks and walkthrough sequence test use Node.js 22+. The infrastructure checks also use npm.

```bash
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
cargo build --locked
./target/debug/piepass story
./target/debug/piepass story turtle
./target/debug/piepass rehearse
npm ci
./target/debug/piepass infra synth-story job-check
./target/debug/piepass infra synth delivery
scripts/rehearse
python3 tests/control_plane.py
python3 tests/fairctl.py
python3 tests/story_infra.py
python3 tests/pages.py
scripts/disclosure
```

| Surface | Evidence |
|---|---|
| PKI | `scripts/rehearse` independently verifies server hostname, client EKU, issuer separation, signed revocation, and Fern’s continued validity using OpenSSL. `piepass badge pip` reads fields from the actual leaf. |
| Data plane | The integration tests run the executable in temporary checkouts. They check a mismatched server name, wrong-cause refusal and failed Fern control, play recall first, then all five scenes, compare credential bytes, exercise individual knocks, and inject a wrong receipt and broken server trust. |
| Control plane | The offline call contract runs real CDK synthesis and the shell lifecycle against a stateful AWS CLI double. It checks listener filter payloads, retries, a lost ACM import response, lost CRL response, mismatched registered contents, single CRL registration and repeated cleanup. No cloud API is contacted. |
| Live log matching | `python3 tests/fairctl.py` checks UTC timestamps, exact run and listener-port matching, presenter IP, disjoint windows and duplicate lines. Use the sandbox procedure below to exercise real log delivery. |
| Presenter deck | Open `docs/present.html` in a browser. Advance with ← and → from the full storefront to the counter and kitchen close-ups. On the clerk, Ribbon and Pie Pincher cue cards, check that the face beside the name matches the speaker and the line fits on a phone. Pause, replay and show the whole terminal. Watch a command type out and the captured HTTP response or failed probe appear beneath it. Choose **Access log →** and check that the matching NLB line belongs to the same caller and door. Read Ribbon’s kitchen 404 before filtering, her empty reply after filtering and her next-door string receipt. At dawn the crow is refused, then Fern arrives and enters with her own credential. The feast is slide 75. Choose **Watch again** to return to the title, or **Explore the lab** to read the cookie courier’s refusal and Ribbon’s successful visit to the same counter. Check reduced motion, phone layout and fullscreen. Toggle **Static version** on a refused attempt to inspect the saved OpenSSL trace, then return to the replay. |
| GitHub Pages | Run `python3 tests/pages.py` to package the staged deck, its artwork and the separate local.txt guide under a project URL. The content checks match every single-probe terminal to its scenario, credential, HTTP observation and masked listener record. |
| Disclosure | Run `scripts/disclosure` on the staged release. It checks for missing and unexpected files, changed media, private preview or signed AWS URLs, account numbers and common credential patterns. The Pages tests check the field masks in all 16 NLB records. Follow the [release review](../CONTRIBUTING.md#disclosure-gate) to inspect media metadata and the first public commit. |

**Two-door show.** Follow the [local terminal walkthrough](LOCAL.md). Run `piepass story` for the continuous run or `piepass story opening|wrong-door|job-check|delivery|recall|turtle` with one scene name. The local doors accept TLS 1.3. The transport test offers TLS 1.2 to a door and checks for a protocol-version alert. The PKI test inspects the P-384 keys and SHA-384 signatures, compares the Authority Key Identifier on the bakery and orchard CRLs to the Subject Key Identifier on each signing CA, and checks CRL signing with an older CA configuration. The story rehearsal checks the cart’s `CN=apple-cart` and exact URI SAN. The original five-scene rehearsal checks its deliberate CN collision. Verify the same `ribbon.pem` and `GET /string` reach a 404 before filtering and TLS alert 49 with no HTTP after filtering, with a 200 at the counter. Check the dawn recall at both doors and Fern’s healthy kitchen receipt. The standalone turtle scene should show a peer TLS unknown-CA alert at the counter followed by Ribbon’s receipt there.

**Original five-scene lab.** Run `piepass scene opening`, `early-shift`, `oven-crew`, `recall`, or `delivery` from a fresh checkout. Each sets its own local policy. A repeated rehearsal reuses the same seven-day leaf certificates. For a new local cast after expiry, move `.lab/local` to a private backup and run `piepass pki init`. Local and AWS runs have separate keys.

**Failure interpretation.** A failed standalone knock returns nonzero. Scene checks compare against explicit expectations. An incorrect receipt, failed server verification, or network outage cannot satisfy a predicted denial. In the local recall fixture, check the peer revocation alert. In AWS, a peer can close without a specific TLS error. The crow must receive no HTTP response, its matched listener record must say `Failed:ClientCertCrlHit`, and Fern must get the kitchen receipt on a fresh connection. A missing record, a timeout or a failed Fern control makes the recall inconclusive.

**Two-NLB control plane.** `python3 tests/story_infra.py` checks the two backend ports and the exact 200/404 receipts, then exercises synthesis and the managed AWS path against command doubles. It checks recovery from a lost ACM or CRL response and verifies that a later teardown error preserves the original log-delivery failure in the CLI output. In an authorized sandbox, use [the two-door capture procedure](WALKTHROUGH.md#capture-the-two-door-show-on-aws) for actual TLS logs.

**Original lab live acceptance.** Follow the [AWS operator runbook](WALKTHROUGH.md#aws-operator-runbook) in an explicitly selected sandbox. Capture the paired probes privately after policy changes, confirm both target groups become healthy, and verify deletion of the lab stacks and ACM certificate. Synthesis, a CLI double, and a loopback TLS handshake cover different parts of the system. A live run is needed to establish NLB behavior and cleanup in a particular account.

**Front-end readiness.** A healthy target group is a backend check. Before evaluating rejected clients, require an exact kitchen receipt from an admitted client on the same listener. The live Opening Bell command retries Pip up to six times at 30-second intervals after transient transport failures, with the policy held fixed. A TLS record error on another probe provides no issuer-specific verdict.

**Opening titles.** At phone and laptop sizes, check that the title sits above the roof and both doors appear in full. The clerk should introduce the feast before the wide shot of the crow. Compare the dawn sign and bracket with the title painting. The two time labels should each appear once on the snow: “Feast morning, six o’clock” to the left of the crow, and “The day before the feast” to the right of the hedgehog. Open `#the-day-before` directly and go back to the title to check both uses of the street painting. After revocation, `#dawn` should show “Back at the kitchen, six o’clock” once on the snow below the door, beside the crow. Disable JavaScript and reload to check the opening picture and heading.

**Widescreen illustrations.** Check the cast, the kitchen visits, the cider stall and the village hall at phone and laptop widths. Each painting should fill its 16∶9 frame from edge to edge with the entire subject visible. At `#market`, step forward twice to see Pip lose her badge, the clerk’s cider card, then the crow finding it. On slide `#shift`, read the kitchen notice above the brass reader at both widths. At `#report`, the open ledger should mark Pip’s 1000 and leave Fern’s 1001 clear.

**Door artwork and terminal type.** Open `#opening` in the illustrated deck. Pip should hold her apple beside the brass reader. Advance to the close-up and the clerk’s explanation, then to Pip’s captured receipt. Compare `#dawn` and `#ferns-shift` for the same red door, closed and open. On a Mac, check the cart’s terminal in replay, static and fullscreen views at laptop and phone widths. The command and reply should use Menlo at the default 16 px and wrap without sideways scrolling.

### Verify a live probe in the original five-scene lab

Use the pinned `fairctl` function in the walkthrough and run
`fairctl present --visitor-cidr "$CIDR"` to enable logging, play all five scenes
with one set of badges, and remove the capture and fair. The sandbox role
also needs GetBucketPolicy, PutBucketPolicy and DeleteBucketPolicy on the fair
bucket, plus GetObject and DeleteObject for its TLS log prefix. After an
interruption or loss of local state, use `fairctl recover "$RUN" --access-logs`
and `fairctl verify "$RUN"`.

In a fair with S3 access logging enabled on its NLB, run
`piepass scene opening --aws --access-logs`. Repeat the command with the
subsequent scene names in story order. The destination must be the fair's
own bucket. The operator needs permission to list the bucket and read the
delivered log files. Use the configured AWS sandbox profile for these calls.

The command prints the underlying OpenSSL invocation. An admitted actor must
receive HTTP 200 and the complete receipt for the door. For a refusal, it
matches the NLB resource, presenter address, listener port and the isolated
connection time window to a single TLS access record. The recorded reason
must match the scene. The signed CRL scene also checks two healthy receipts
before registering the recall. Raw batches and probe windows stay under
`.lab/aws/evidence` for private inspection. The illustrated deck replays its recorded AWS evidence offline.

The Rust `story` subcommand calls `scripts/shared-kitchen`, which reads `lab/story.json`, prepares its own PKI and executes the underlying OpenSSL commands.
